#!/usr/bin/env python3
"""Render this episode through VoiceStudio's existing TTS and audiobook core."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import threading
import tempfile
import time

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
CACHE_ROOT = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser()
PODCAST_CACHE = CACHE_ROOT / "voicestudio-podcast"
os.environ.setdefault(
    "OMNIVOICE_DATA_DIR",
    os.environ.get("PODCAST_DATA_DIR", str(PODCAST_CACHE / "app-data")),
)
os.environ.setdefault("HF_HOME", str(CACHE_ROOT / "huggingface"))
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

import numpy as np
import psutil
import soundfile as sf
import torch
from services.audiobook import Span, parse_audiobook_script, synthesize_chapter
from services.longform_render import SegmentCache
from services.model_acceptance import ensure_engine_accepted
from services.tts_backend import SherpaOnnxBackend
from services.watermark import mark_synthetic

MODELS = Path(os.environ.get("PODCAST_MODEL_DIR", PODCAST_CACHE / "models")).expanduser()
MODEL_DIRS = {
    "Alex": MODELS / "vits-piper-en_US-ryan-high",
    "Maya": MODELS / "vits-piper-en_GB-cori-high",
}
SAMPLE_RATE = 22050


def save_json(path, value):
    temp = Path(str(path) + ".tmp")
    temp.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temp.replace(path)


def digest(path):
    h = hashlib.sha256()
    with open(path, "rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


class EnginePair:
    def __init__(self):
        self.engines = {}
        for speaker, folder in MODEL_DIRS.items():
            os.environ["OMNIVOICE_SHERPA_MODEL"] = str(folder)
            backend = SherpaOnnxBackend()
            ensure_engine_accepted("sherpa-onnx", backend.model_identity())
            backend._ensure_loaded()
            self.engines[speaker] = backend

    def synth(self, text, voice_id, speed=None):
        # All speech uses the repository adapter and provenance chokepoint.
        backend = self.engines[voice_id]
        audio = backend.generate(text, speed=speed or 1.0, speaker_id=0)
        return mark_synthetic(audio, backend.sample_rate, context="amazon_podcast")


class Monitor:
    def __init__(self):
        self.peak_rss = 0
        self.samples = []
        self.stop = threading.Event()
        self.proc = psutil.Process()
        self.cpu_start = self.proc.cpu_times()
        self.started = time.perf_counter()
        self.thread = threading.Thread(target=self.sample, daemon=True)

    def sample(self):
        while not self.stop.is_set():
            self.peak_rss = max(self.peak_rss, self.proc.memory_info().rss)
            self.samples.append(self.proc.cpu_percent())
            self.stop.wait(0.25)

    def finish(self):
        self.stop.set()
        self.thread.join()
        cpu = self.proc.cpu_times()
        wall = time.perf_counter() - self.started
        seconds = cpu.user + cpu.system - self.cpu_start.user - self.cpu_start.system
        return {"wall_seconds": wall, "cpu_seconds": seconds,
                "average_process_cpu_percent": seconds / wall * 100,
                "peak_process_rss_bytes": self.peak_rss, "rss_sampling_interval_seconds": 0.25,
                "gpu": None, "vram_bytes": None}


def previews(pair):
    folder = OUT / "previews"
    folder.mkdir(exist_ok=True)
    text = "Imagine waking before sunrise. The air is warm, and the forest is already alive. What makes this place so extraordinary?"
    results = []
    for speaker in MODEL_DIRS:
        for speed in (1.0, 0.9):
            started = time.perf_counter()
            audio = pair.synth(text, speaker, speed)
            path = folder / f"{speaker.lower()}_speed_{speed:.1f}.wav"
            sf.write(path, audio.squeeze().numpy(), SAMPLE_RATE, subtype="FLOAT")
            elapsed = time.perf_counter() - started
            duration = audio.shape[-1] / SAMPLE_RATE
            results.append({"speaker": speaker, "speed": speed, "text": text,
                            "duration_seconds": duration, "generation_seconds": elapsed,
                            "real_time_factor": elapsed / duration, "file": str(path.relative_to(OUT))})
            print(json.dumps(results[-1]), flush=True)
    save_json(OUT / "preview_results.json", results)
    for speaker in MODEL_DIRS:
        shutil.copyfile(folder / f"{speaker.lower()}_speed_0.9.wav", OUT / f"voice_{speaker.lower()}_preview.wav")


def feature_tests(pair):
    folder = OUT / "feature_tests"
    folder.mkdir(exist_ok=True)
    script = "# Recovery test\n[voice:Alex] Listen to the [slow]living forest[/slow]. [pause 500ms]\n[voice:Maya] [emphasis]Every tree matters.[/emphasis]"
    plan = parse_audiobook_script(script)
    spans = plan.chapters[0].spans
    recovery_cache = tempfile.mkdtemp(prefix="recovery-", dir=folder)
    cache = SegmentCache(recovery_cache, sample_rate=SAMPLE_RATE,
                         engine_id="sherpa-onnx", voice_sig={k: str(v) for k, v in MODEL_DIRS.items()})
    interrupted = False
    calls = 0

    def fail_once(text, voice, speed):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise RuntimeError("Deliberate interruption after a completed cached span")
        return pair.synth(text, voice, speed)

    try:
        synthesize_chapter(spans, fail_once, SAMPLE_RATE, segment_cache=cache)
    except RuntimeError:
        interrupted = True
    hits_before = cache.hits
    audio, duration = synthesize_chapter(spans, pair.synth, SAMPLE_RATE, segment_cache=cache)
    recovery_hits = cache.hits - hits_before
    sf.write(folder / "recovered.wav", audio.squeeze().numpy(), SAMPLE_RATE, subtype="FLOAT")
    hits_before = cache.hits
    audio2, _ = synthesize_chapter(spans, pair.synth, SAMPLE_RATE, segment_cache=cache)
    sf.write(folder / "cached_repeat.wav", audio2.squeeze().numpy(), SAMPLE_RATE, subtype="FLOAT")
    # Test actual inline pronunciation resolution through the same longform core.
    pronunciation_text = "The [[Rio Negro|Rio Nehgro]] is a dark-water river in the Amazon basin."
    lex_audio, _ = synthesize_chapter([Span("Maya", pronunciation_text)], pair.synth, SAMPLE_RATE)
    sf.write(folder / "pronunciation.wav", lex_audio.squeeze().numpy(), SAMPLE_RATE, subtype="FLOAT")
    result = {"deliberate_interruption_exercised": interrupted,
              "resume_cache_hits": recovery_hits, "repeat_cache_hits": cache.hits - hits_before,
              "cached_repeat_max_absolute_difference": float((audio - audio2).abs().max()),
              "duration_seconds": duration, "parsed_spans": [s.to_dict() for s in spans],
              "pause_speed_emphasis_parser_executed": True,
              "pronunciation_override_executed": True,
              "pronunciation_input": pronunciation_text,
              "emotion_laughter_sigh_whisper_voice_design_seed": "unsupported by selected adapter"}
    save_json(OUT / "feature_results.json", result)
    print(json.dumps(result), flush=True)


def compare_models(pair):
    folder = OUT / "engine_comparisons"
    folder.mkdir(exist_ok=True)
    dialogue = [
        ("Alex", "At sunrise, the Amazon feels like a world waking in every direction. How can one forest hold so many different lives?"),
        ("Maya", "Because it is a web of relationships. Trees, rivers, fungi, and animals keep changing one another. A tiny insect can help a towering tree reproduce, while the river carries food into the flooded forest. That is what makes protecting the connections so important."),
    ]
    os.environ["OMNIVOICE_SHERPA_MODEL"] = str(MODELS / "vctk-fp32")
    vctk = SherpaOnnxBackend()
    ensure_engine_accepted("sherpa-onnx", vctk.model_identity())
    results = []
    for name in ("piper_high", "vctk"):
        started = time.perf_counter()
        pieces = []
        for speaker, text in dialogue:
            if name == "piper_high":
                audio = pair.synth(text, speaker, 0.65)
            else:
                audio = vctk.generate(text, speaker_id=4 if speaker == "Alex" else 57, speed=0.65)
                audio = mark_synthetic(audio, SAMPLE_RATE, context="amazon_comparison")
            if pieces:
                pieces.append(torch.zeros(int(SAMPLE_RATE * 0.3)))
            pieces.append(audio.reshape(-1))
        audio = torch.cat(pieces)
        path = folder / f"{name}.wav"
        sf.write(path, audio.numpy(), SAMPLE_RATE, subtype="FLOAT")
        duration = len(audio) / SAMPLE_RATE
        results.append({"configuration": name, "engine": "sherpa-onnx",
                        "speed": 0.65, "sample_rate": SAMPLE_RATE,
                        "duration_seconds": duration, "generation_seconds": time.perf_counter() - started,
                        "vctk_speaker_ids": {"Alex": 4, "Maya": 57} if name == "vctk" else None,
                        "file_sha256": digest(path), "dialogue": dialogue})
        print(json.dumps(results[-1]), flush=True)
    save_json(folder / "results.json", results)


def generate(pair, speed, limit=None):
    rows = json.loads((OUT / "dialogue.json").read_text())
    if limit:
        rows = rows[:limit]
    folder = OUT / "segments"
    folder.mkdir(exist_ok=True)
    voices = {k: digest(next(v.glob("*.onnx"))) for k, v in MODEL_DIRS.items()}
    cache = SegmentCache(str(OUT / "generation_cache"), sample_rate=SAMPLE_RATE,
                         engine_id="sherpa-onnx", voice_sig=voices, extra_sig="piper-high-native-v1")
    previous = {}
    manifest_path = OUT / "segment_manifest.json"
    if manifest_path.exists():
        previous = {r["id"]: r for r in json.loads(manifest_path.read_text())}
    results = []
    for row in rows:
        key = hashlib.sha256(json.dumps([row, speed, voices], sort_keys=True).encode()).hexdigest()
        path = folder / f"turn_{row['id']:04d}.wav"
        old = previous.get(row["id"])
        if old and old.get("key") == key and path.exists() and digest(path) == old.get("sha256"):
            results.append(old)
            print(f"Reused {row['id']}/{len(rows)}", flush=True)
            continue
        started = time.perf_counter()
        error = None
        for attempt in range(1, 4):
            try:
                audio, duration = synthesize_chapter(
                    [Span(row["speaker"], row["text"], speed=speed)], pair.synth,
                    SAMPLE_RATE, trim_edges=True, crossfade_ms=30, segment_cache=cache)
                values = audio.squeeze().numpy()
                if not np.isfinite(values).all() or duration < 0.15 or np.max(np.abs(values)) > 1:
                    raise RuntimeError("Invalid generated samples")
                temp = path.with_suffix(".partial.wav")
                sf.write(temp, values, SAMPLE_RATE, subtype="FLOAT")
                temp.replace(path)
                error = None
                break
            except Exception as exc:
                error = str(exc)
                print(f"Turn {row['id']} attempt {attempt} failed: {exc}", flush=True)
        if error:
            save_json(OUT / "failure.json", {"id": row["id"], "error": error})
            raise RuntimeError(error)
        result = {**row, "key": key, "sha256": digest(path), "file": str(path.relative_to(OUT)),
                  "duration_seconds": duration, "generation_seconds": time.perf_counter() - started,
                  "attempts": attempt, "speed": speed, "sample_rate": SAMPLE_RATE}
        results.append(result)
        save_json(manifest_path, results + [r for i, r in previous.items() if i > row["id"]])
        print(f"Generated {row['id']}/{len(rows)} {row['speaker']} {duration:.2f}s in {result['generation_seconds']:.2f}s", flush=True)
    if limit:
        selected_ids = {row["id"] for row in rows}
        retained = [row for row in previous.values() if row["id"] not in selected_ids]
        results = sorted(results + retained, key=lambda row: row["id"])
    save_json(manifest_path, results)


def assemble():
    rows = json.loads((OUT / "dialogue.json").read_text())
    manifest = json.loads((OUT / "segment_manifest.json").read_text())
    if len(rows) != len(manifest):
        raise RuntimeError(f"Episode incomplete: {len(manifest)} of {len(rows)} turns")
    timeline = []
    position = 0
    with sf.SoundFile(OUT / "raw_conversation.wav", "w", samplerate=SAMPLE_RATE,
                      channels=1, subtype="FLOAT") as stream:
        for index, (row, result) in enumerate(zip(rows, manifest)):
            assert row["id"] == result["id"] and row["text"] == result["text"]
            path = OUT / result["file"]
            assert digest(path) == result["sha256"]
            audio, sr = sf.read(path, dtype="float32")
            assert sr == SAMPLE_RATE
            start = position / sr
            stream.write(audio)
            position += len(audio)
            timeline.append({**row, "start": start, "end": position / sr})
            if index + 1 < len(rows):
                new_chapter = row["chapter"] != rows[index + 1]["chapter"]
                gap = int(sr * (0.75 if new_chapter else 0.30))
                stream.write(np.zeros(gap, dtype="float32"))
                position += gap
    save_json(OUT / "timeline.json", timeline)
    print(f"Assembled {position/SAMPLE_RATE:.2f} seconds", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--phase", choices=["previews", "features", "compare", "generate", "assemble", "all"], default="all")
    parser.add_argument("--speed", type=float, default=0.67)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    torch.set_num_threads(2)
    monitor = Monitor()
    monitor.thread.start()
    try:
        pair = None if args.phase == "assemble" else EnginePair()
        if args.phase in ("previews", "all"):
            previews(pair)
        if args.phase in ("features", "all"):
            feature_tests(pair)
        if args.phase == "compare":
            compare_models(pair)
        if args.phase in ("generate", "all"):
            generate(pair, args.speed, args.limit)
        if args.phase in ("assemble", "all") and not args.limit:
            assemble()
    finally:
        metrics = monitor.finish()
        save_json(OUT / f"process_metrics_{args.phase}.json", metrics)


if __name__ == "__main__":
    main()
