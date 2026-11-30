#!/usr/bin/env python3
"""Master repository-generated speech and add original procedural atmosphere.

Run with the repository's Python interpreter. Raw speech remains untouched.
Subtitle cue timing is interpolated within measured speaking turns, without
claiming word-level alignment or an independent transcription.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import sys
import tempfile

import numpy as np
import soundfile as sf
from scipy.signal import butter, sosfilt


SAMPLE_RATE = 48000
TITLE = "Inside the Amazon: The Living Heart of Earth"


def execute(arguments: list[str]) -> str:
    process = subprocess.run(arguments, text=True, capture_output=True)
    if process.returncode:
        raise RuntimeError(process.stderr[-6000:])
    return process.stderr


def loudness(path: Path) -> dict:
    output = execute([
        "ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
        "loudnorm=I=-16:TP=-1.2:LRA=11:print_format=json", "-f", "null", "-",
    ])
    objects = re.findall(r'\{\s*"input_i".*?\}', output, flags=re.S)
    if not objects:
        raise RuntimeError(f"ffmpeg returned no loudness measurement for {path}")
    result = json.loads(objects[-1])
    return {key: float(value) if key != "normalization_type" else value
            for key, value in result.items()}


def master(source: Path, target: Path) -> dict:
    measured = loudness(source)
    normalization = (
        "loudnorm=I=-16:TP=-1.2:LRA=11:linear=true:"
        f"measured_I={measured['input_i']}:"
        f"measured_TP={measured['input_tp']}:"
        f"measured_LRA={measured['input_lra']}:"
        f"measured_thresh={measured['input_thresh']}:"
        f"offset={measured['target_offset']}"
    )
    execute([
        "ffmpeg", "-hide_banner", "-y", "-i", str(source), "-af",
        normalization, "-ar", str(SAMPLE_RATE), "-ac", "2", "-c:a",
        "pcm_s24le", "-metadata", f"title={TITLE}", "-metadata",
        "comment=Synthetic fictional speakers generated locally with VoiceStudio",
        str(target),
    ])
    return measured


def encode_mp3(source: Path, target: Path) -> dict:
    attenuation = 0.0
    for _ in range(4):
        execute([
            "ffmpeg", "-hide_banner", "-y", "-i", str(source), "-af",
            f"volume={attenuation}dB", "-c:a", "libmp3lame", "-b:a", "192k",
            "-ar", str(SAMPLE_RATE), "-ac", "2", "-metadata", f"title={TITLE}",
            "-metadata", "comment=Synthetic fictional voices; local VoiceStudio inference",
            str(target),
        ])
        measured = loudness(target)
        if measured["input_tp"] <= -1.0:
            return {"encoder_gain_db": attenuation, "loudness": measured}
        attenuation -= measured["input_tp"] + 1.15
    raise RuntimeError(f"Unable to keep encoded true peak below -1 dBTP: {target}")


def shaped_noise(rng: np.random.Generator, frames: int, low: float,
                 high: float, amplitude: float) -> np.ndarray:
    noise = rng.standard_normal((frames, 2), dtype=np.float32)
    coefficients = butter(2, [low, high], btype="bandpass", fs=SAMPLE_RATE, output="sos")
    filtered = sosfilt(coefficients, noise, axis=0).astype(np.float32)
    rms = math.sqrt(float(np.mean(np.square(filtered), dtype=np.float64)))
    filtered *= amplitude / max(rms, 1e-9)
    return filtered


def add_music(bed: np.ndarray, start: int, length: int, closing: bool) -> None:
    length = min(length, len(bed) - start)
    if length <= 0:
        return
    time = np.arange(length, dtype=np.float64) / SAMPLE_RATE
    envelope = np.sin(np.linspace(0, math.pi, length)) ** 1.4
    # Original pentatonic notes and open fifths. No recordings or sampled music.
    fundamentals = [146.832, 220.0, 293.665, 329.628] if closing else [146.832, 220.0, 293.665]
    for index, frequency in enumerate(fundamentals):
        tone = np.sin(2 * math.pi * frequency * time + 0.15 * np.sin(time * 0.5))
        tone += 0.16 * np.sin(2 * math.pi * 2 * frequency * time)
        tone *= envelope * (0.004 / len(fundamentals))
        bed[start:start + length, index % 2] += tone.astype(np.float32)
        bed[start:start + length, (index + 1) % 2] += (tone * 0.65).astype(np.float32)


def procedural_bed(frames: int) -> np.ndarray:
    rng = np.random.default_rng(729104)
    # Bed RMS is approximately 40 dB below normalised spoken programme level.
    bed = shaped_noise(rng, frames, 100, 1800, 0.00050)
    bed += shaped_noise(rng, frames, 1500, 8500, 0.00035)
    bed += shaped_noise(rng, frames, 2800, 4200, 0.00015)
    duration = frames / SAMPLE_RATE
    for when in np.arange(3.5, duration - 1, 19.0):
        start = int((when + rng.uniform(-1, 1)) * SAMPLE_RATE)
        length = int(rng.uniform(0.22, 0.50) * SAMPLE_RATE)
        length = min(length, frames - start)
        time = np.arange(length, dtype=np.float64) / SAMPLE_RATE
        frequency = rng.uniform(1500, 2600)
        phase = 2 * math.pi * (frequency * time + 350 * time**2)
        phase += 1.4 * np.sin(2 * math.pi * 17 * time)
        chirp = (np.sin(phase) * np.sin(np.linspace(0, math.pi, length))**2 * 0.003)
        pan = rng.uniform(0.15, 0.85)
        bed[start:start + length, 0] += (chirp * pan).astype(np.float32)
        bed[start:start + length, 1] += (chirp * (1 - pan)).astype(np.float32)
    # Fade the atmosphere in and out under the existing spoken introduction.
    fade = min(int(2.5 * SAMPLE_RATE), frames // 2)
    bed[:fade] *= np.linspace(0, 1, fade, dtype=np.float32)[:, None]
    bed[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
    add_music(bed, 0, int(12 * SAMPLE_RATE), False)
    add_music(bed, max(0, frames - int(18 * SAMPLE_RATE)), int(18 * SAMPLE_RATE), True)
    return bed


def timestamp(seconds: float) -> str:
    milliseconds = max(0, round(seconds * 1000))
    hours, milliseconds = divmod(milliseconds, 3600000)
    minutes, milliseconds = divmod(milliseconds, 60000)
    seconds, milliseconds = divmod(milliseconds, 1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{milliseconds:03}"


def read_timeline(path: Path) -> list[dict]:
    if not path.exists():
        return []
    timeline = json.loads(path.read_text())
    if isinstance(timeline, dict):
        timeline = timeline.get("segments", timeline.get("turns", []))
    return timeline


def balance_speaker_levels(samples: np.ndarray, timeline: list[dict],
                           scale: float, scratch: Path) -> dict:
    """Apply one measured gain per speaker, preserving within-voice dynamics."""
    if not timeline:
        return {"status": "timeline absent; per-speaker balancing unavailable"}
    intervals: dict[str, list[tuple[int, int]]] = {}
    previous_end = 0
    for turn in timeline:
        start = round(float(turn.get("start", turn.get("start_s", 0))) * scale * SAMPLE_RATE)
        end = round(float(turn.get("end", turn.get("end_s", 0))) * scale * SAMPLE_RATE)
        end = min(end, len(samples))
        if start < previous_end or start < 0 or end <= start:
            raise ValueError("Speaker balancing requires ordered, nonoverlapping speaking intervals")
        intervals.setdefault(turn["speaker"], []).append((start, end))
        previous_end = end

    levels = {}
    for index, (speaker, ranges) in enumerate(intervals.items()):
        speaker_path = scratch / f"speaker-{index}-before.wav"
        with sf.SoundFile(speaker_path, "w", samplerate=SAMPLE_RATE,
                          channels=samples.shape[1], subtype="FLOAT") as stream:
            for start, end in ranges:
                stream.write(samples[start:end])
        levels[speaker] = loudness(speaker_path)["input_i"]
    if not all(math.isfinite(value) for value in levels.values()):
        raise ValueError("A speaker has no measurable programme loudness")
    target = sum(levels.values()) / len(levels)
    results = {}
    for index, (speaker, ranges) in enumerate(intervals.items()):
        gain_db = target - levels[speaker]
        gain = 10 ** (gain_db / 20)
        for start, end in ranges:
            samples[start:end] *= gain
        after_path = scratch / f"speaker-{index}-after.wav"
        with sf.SoundFile(after_path, "w", samplerate=SAMPLE_RATE,
                          channels=samples.shape[1], subtype="FLOAT") as stream:
            for start, end in ranges:
                stream.write(samples[start:end])
        results[speaker] = {
            "original_integrated_lufs": levels[speaker], "constant_gain_db": gain_db,
            "balanced_integrated_lufs": loudness(after_path)["input_i"],
            "turns": len(ranges),
        }
    return {"status": "applied", "method": "constant gain per speaker from concatenated measured speaking turns",
            "target_integrated_lufs_before_program_master": target, "speakers": results}


def write_navigation(folder: Path, timeline_path: Path, scale: float, duration: float) -> dict:
    if not timeline_path.exists():
        return {"status": "timeline absent; subtitles and chapters omitted"}
    timeline = read_timeline(timeline_path)
    chapters = []
    cues = []
    last_chapter = None
    for turn in timeline:
        start = float(turn.get("start", turn.get("start_s", 0))) * scale
        end = float(turn.get("end", turn.get("end_s", start))) * scale
        chapter = turn.get("chapter", "Episode")
        if chapter != last_chapter:
            if chapters:
                chapters[-1]["end_seconds"] = start
            chapters.append({"title": chapter, "start_seconds": start})
            last_chapter = chapter
        words = turn["text"].split()
        pieces = [words[index:index + 11] for index in range(0, len(words), 11)]
        offset = 0
        for piece in pieces:
            cue_start = start + (end - start) * offset / max(1, len(words))
            offset += len(piece)
            cue_end = start + (end - start) * offset / max(1, len(words))
            cues.append(f"{len(cues) + 1}\n{timestamp(cue_start)} --> {timestamp(cue_end)}\n"
                        f"{turn['speaker']}: {' '.join(piece)}\n")
    if chapters:
        chapters[-1]["end_seconds"] = duration
    (folder / "chapters.json").write_text(json.dumps({
        "title": TITLE, "timing_basis": "measured turn boundaries after tempo adjustment",
        "chapters": chapters,
    }, indent=2) + "\n")
    (folder / "transcript.srt").write_text("\n".join(cues))
    return {"chapters": len(chapters), "subtitle_cues": len(cues),
            "subtitle_timing": "interpolated within generated turn; not word aligned"}


def signal_metrics(path: Path, scratch: Path) -> dict:
    decoded = scratch / f"{path.stem}-decode.wav"
    execute(["ffmpeg", "-hide_banner", "-y", "-i", str(path), "-c:a", "pcm_f32le", str(decoded)])
    samples, sample_rate = sf.read(decoded, dtype="float32", always_2d=True)
    finite = np.isfinite(samples)
    peak = float(np.max(np.abs(samples)))
    block_size = sample_rate // 10
    full_blocks = len(samples) // block_size
    block_power = np.mean(samples[:full_blocks * block_size].reshape(full_blocks, block_size, -1)**2,
                          axis=(1, 2))
    quiet = block_power < 10**(-55 / 10)
    longest = current = 0
    for is_quiet in quiet:
        current = current + 1 if is_quiet else 0
        longest = max(longest, current)
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return {"duration_seconds": len(samples) / sample_rate, "sample_rate": sample_rate,
            "channels": samples.shape[1], "file_bytes": path.stat().st_size,
            "sha256": digest.hexdigest(), "nonfinite_samples": int(np.size(finite) - np.count_nonzero(finite)),
            "sample_peak_dbfs": 20 * math.log10(max(peak, 1e-12)),
            "full_scale_samples": int(np.count_nonzero(np.abs(samples) >= 1)),
            "longest_quiet_run_seconds_at_minus55_dbfs": longest / 10,
            "quiet_fraction_at_minus55_dbfs": float(np.mean(quiet))}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=Path(__file__).parent / "raw_conversation.wav")
    parser.add_argument("--output-dir", type=Path, default=Path(__file__).parent)
    parser.add_argument("--timeline", type=Path)
    parser.add_argument("--allow-duration-outside-target", action="store_true",
                        help="Export a partial result while explicitly reporting the duration failure")
    arguments = parser.parse_args()
    folder = arguments.output_dir.resolve()
    folder.mkdir(parents=True, exist_ok=True)
    information = sf.info(arguments.input)
    duration = information.duration
    tempo = 1.0
    if not 1170 <= duration <= 1230:
        tempo = duration / 1200
        if not 0.88 <= tempo <= 1.12:
            if arguments.allow_duration_outside_target:
                tempo = 1.0
            else:
                raise RuntimeError(f"Raw duration {duration:.2f}s requires content/pacing correction before mastering")
    report = {
        "raw_input": str(arguments.input.resolve()), "raw_sample_rate": information.samplerate,
        "raw_duration_seconds": duration, "tempo_ratio": tempo,
        "resampling": "48 kHz delivery export preserves source fidelity limits",
        "ambience": "Original deterministic procedural filtered noise, synthetic chirps and synthesized music",
        "ambience_seed": 729104, "ambience_external_recordings": False,
        "master_target": {"integrated_lufs": -16, "true_peak_dbtp": -1.2, "channels": 2,
                          "sample_rate": SAMPLE_RATE},
        "files": {},
    }
    with tempfile.TemporaryDirectory(prefix="podcast-master-", dir=folder) as temporary:
        scratch = Path(temporary)
        prepared = scratch / "clean-premaster.wav"
        filters = f"aresample={SAMPLE_RATE}"
        if tempo != 1.0:
            filters = f"atempo={tempo},{filters}"
        execute(["ffmpeg", "-hide_banner", "-y", "-i", str(arguments.input), "-af", filters,
                 "-ac", "2", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_f32le", str(prepared)])
        clean_samples, _ = sf.read(prepared, dtype="float32", always_2d=True)
        timeline_path = arguments.timeline or folder / "timeline.json"
        report["speaker_balancing"] = balance_speaker_levels(
            clean_samples, read_timeline(timeline_path), 1 / tempo, scratch)
        sf.write(prepared, clean_samples, SAMPLE_RATE, subtype="FLOAT")
        report["duration_target_passed"] = 1170 <= len(clean_samples) / SAMPLE_RATE <= 1230
        report["navigation"] = write_navigation(folder, timeline_path,
                                                  1 / tempo, len(clean_samples) / SAMPLE_RATE)
        cinematic_premaster = scratch / "cinematic-premaster.wav"
        sf.write(cinematic_premaster, clean_samples + procedural_bed(len(clean_samples)), SAMPLE_RATE,
                 subtype="FLOAT")
        for name, source in [("clean", prepared), ("cinematic", cinematic_premaster)]:
            wav = folder / f"amazon_rainforest_{name}.wav"
            mp3 = wav.with_suffix(".mp3")
            print(f"Mastering {name}", flush=True)
            before = master(source, wav)
            mp3_encoding = encode_mp3(wav, mp3)
            for path in [wav, mp3]:
                stats = signal_metrics(path, scratch)
                stats["loudness"] = mp3_encoding["loudness"] if path == mp3 else loudness(path)
                stats["true_peak_passed"] = stats["loudness"]["input_tp"] <= -1.0
                stats["playable_decode_passed"] = True
                report["files"][path.name] = stats
            report["files"][wav.name]["premaster_loudness"] = before
            report["files"][mp3.name]["mp3_encoder_gain_db"] = mp3_encoding["encoder_gain_db"]
    (folder / "mastering_results.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps({"duration_target_passed": report["duration_target_passed"],
                      "files": list(report["files"])}), flush=True)


if __name__ == "__main__":
    main()
