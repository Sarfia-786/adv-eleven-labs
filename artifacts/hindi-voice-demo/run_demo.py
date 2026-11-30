#!/usr/bin/env python3
"""Reproduce, resume and master the four local Hindi voice comparisons."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np
import soundfile as sf


ROOT = Path(__file__).resolve().parent
REPOSITORY = ROOT.parents[1]
sys.path.insert(0, str(REPOSITORY / "backend"))
VERSION = "hindi-repository-demo-v1"
SPEED = 0.96
MODEL_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models"
MODELS = {
    "kokoro": {
        "directory": "kokoro-multi-lang-v1_0", "graph": "model.onnx",
        "identity": "hexgrad/Kokoro-82M v1.0", "sample_rate": 24000,
        "license": "Apache-2.0 for model; bundled eSpeak component has separate GPL terms",
        "parameters": 82000000,
    },
    "piper_female": {
        "directory": "vits-piper-hi_IN-priyamvada-medium", "graph": "hi_IN-priyamvada-medium.onnx",
        "identity": "Piper hi_IN/priyamvada/medium", "sample_rate": 22050,
        "license": "Dataset card specifies CC-BY-NC-SA-4.0; noncommercial evaluation",
        "parameters": None,
    },
    "piper_male": {
        "directory": "vits-piper-hi_IN-pratham-medium", "graph": "hi_IN-pratham-medium.onnx",
        "identity": "Piper hi_IN/pratham/medium", "sample_rate": 22050,
        "license": "Dataset card specifies CC-BY-NC-SA-4.0; noncommercial evaluation",
        "parameters": None,
    },
}
VOICES = {
    "kokoro_female": {"model": "kokoro", "speaker_id": 31, "preset": "hf_alpha", "gender": "female"},
    "kokoro_male": {"model": "kokoro", "speaker_id": 33, "preset": "hm_omega", "gender": "male"},
    "piper_female": {"model": "piper_female", "speaker_id": 0, "preset": "priyamvada", "gender": "female"},
    "piper_male": {"model": "piper_male", "speaker_id": 0, "preset": "pratham", "gender": "male"},
}


def digest(path: Path) -> str:
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def save_json(path: Path, value) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def execute(arguments: list[str]) -> str:
    process = subprocess.run(arguments, capture_output=True, text=True)
    if process.returncode:
        raise RuntimeError(process.stderr[-6000:])
    return process.stderr


def measure_loudness(path: Path) -> dict:
    output = execute(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-af",
                      "loudnorm=I=-19:TP=-1.2:LRA=11:print_format=json", "-f", "null", "-"])
    matches = re.findall(r'\{\s*"input_i".*?\}', output, re.S)
    if not matches:
        raise RuntimeError(f"No loudness result for {path.name}")
    return {key: value if key == "normalization_type" else float(value)
            for key, value in json.loads(matches[-1]).items()}


def inspect_audio(path: Path) -> dict:
    data, rate = sf.read(path, dtype="float32", always_2d=True)
    if not len(data) or not np.isfinite(data).all():
        raise ValueError(f"Empty or nonfinite audio: {path}")
    information = sf.info(path)
    peak = float(np.max(np.abs(data)))
    return {"file": path.name, "sha256": digest(path), "file_bytes": path.stat().st_size,
            "duration_seconds": len(data) / rate, "sample_rate": rate,
            "channels": data.shape[1], "subtype": information.subtype,
            "nonfinite_samples": int(np.count_nonzero(~np.isfinite(data))),
            "full_scale_samples": int(np.count_nonzero(np.abs(data) >= 1)),
            "sample_peak_dbfs": 20 * math.log10(max(peak, 1e-12))}


def input_key(text: str, voice: dict, model: dict, speed: float) -> str:
    parameters = {"pipeline_version": VERSION, "text": text, "engine": "sherpa-onnx",
                  "model_sha256": model["files"][model["graph"]]["sha256"],
                  "voices_sha256": model["files"].get("voices.bin", {}).get("sha256"),
                  "speaker_id": voice["speaker_id"], "preset": voice["preset"],
                  "speed": speed, "language": "hi"}
    return hashlib.sha256(json.dumps(parameters, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def inventory(model_root: Path) -> dict:
    result = {"source": "official Sherpa-ONNX release exports", "models": {}}
    for name, specification in MODELS.items():
        directory = model_root / specification["directory"]
        files = {}
        for filename in [specification["graph"], "voices.bin", "tokens.txt", "MODEL_CARD",
                         "LICENSE", "README.md", specification["graph"] + ".json"]:
            path = directory / filename
            if path.exists():
                files[filename] = {"sha256": digest(path), "file_bytes": path.stat().st_size}
        if specification["graph"] not in files:
            raise FileNotFoundError(f"Download and unpack the model before generating: {directory}")
        archive = model_root / (specification["directory"] + ".tar.bz2")
        result["models"][name] = {
            **specification, "files": files,
            "revision": "Exact exported graph and voice table pinned by SHA256",
            "upstream_huggingface_revision": "not recorded for this release export",
            "archive_url": f"{MODEL_RELEASE}/{archive.name}",
            "archive_sha256": digest(archive) if archive.exists() else None,
        }
    return result


def baseline_timing(name: str, path: Path) -> dict:
    engine = name.split("_")[0]
    measurements_path = ROOT / f"{engine}_measurements.json"
    measurements = json.loads(measurements_path.read_text())
    row = next(row for row in measurements if row["voice"] == VOICES[name]["gender"])
    information = sf.info(path)
    if information.samplerate != row["sample_rate"] or abs(information.duration - row["audio_seconds"]) > 0.001:
        raise ValueError(f"Raw WAV does not match its recorded inference measurement: {name}")
    return {
        "inference_seconds_including_load": row.get("inference_seconds_including_first_load",
                                                   row.get("inference_seconds_including_load")),
        "evidence_file": measurements_path.name,
        "evidence_sha256": digest(measurements_path),
        "provenance": "Repository mark_synthetic attempted; AudioSeal checkpoint download blocked in recorded run",
    }


def synthesize(name: str, voice: dict, model: dict, model_root: Path,
               text: str, speed: float, output: Path) -> dict:
    os.environ["OMNIVOICE_SHERPA_MODEL"] = str(model_root / model["directory"])
    # Keep this standalone comparison's files beside its selected model cache.
    # Explicit application bindings continue to determine the active settings.
    os.environ.setdefault("OMNIVOICE_DATA_DIR", str(model_root.parent / "hindi-demo-data"))
    os.environ.setdefault("XDG_CACHE_HOME", str(model_root.parent / "hindi-demo-cache"))
    from services.model_acceptance import ensure_engine_accepted
    from services.tts_backend import SherpaOnnxBackend
    from services.watermark import mark_synthetic

    backend = SherpaOnnxBackend()
    ensure_engine_accepted("sherpa-onnx", backend.model_identity())
    started = time.perf_counter()
    options = {"speaker_id": voice["speaker_id"], "speed": speed, "language": "hi"}
    if voice["model"] == "kokoro":
        options["voice"] = voice["preset"]
    waveform = backend.generate(text, **options)
    elapsed = time.perf_counter() - started
    marked = mark_synthetic(waveform, backend.sample_rate, context="hindi-voice-demo")
    sf.write(output, marked.detach().cpu().numpy().reshape(-1), backend.sample_rate, subtype="FLOAT")
    return {"inference_seconds_including_load": elapsed,
            "provenance": "Repository mark_synthetic invoked with existing preferences and failure policy",
            "watermark_changed_tensor": marked is not waveform}


def generate(arguments, model_root: Path) -> None:
    text = (ROOT / "reference.txt").read_text().strip()
    models = inventory(model_root)
    save_json(ROOT / "model_inventory.json", models)
    manifest_path = ROOT / "generation_manifest.json"
    previous = json.loads(manifest_path.read_text()) if manifest_path.exists() else {"samples": {}}
    current = {"pipeline_version": VERSION, "reference_sha256": digest(ROOT / "reference.txt"),
               "language": "Hindi", "speed": arguments.speed, "samples": {}}
    for name, voice in VOICES.items():
        model = models["models"][voice["model"]]
        key = input_key(text, voice, model, arguments.speed)
        output = ROOT / f"{name}.wav"
        saved = previous["samples"].get(name)
        if not arguments.force and saved and saved["input_key"] == key and output.exists() and digest(output) == saved["raw_audio"]["sha256"]:
            current["samples"][name] = saved
            print(f"Reused {name}", flush=True)
        else:
            if arguments.adopt_existing and not arguments.force:
                if arguments.speed != SPEED:
                    raise ValueError("Recorded baseline uses speed 0.96; adoption requires that exact speed")
                timing = baseline_timing(name, output)
                origin = "adopted recorded real repository inference"
            else:
                print(f"Generating {name} with repository backend", flush=True)
                timing = synthesize(name, voice, model, model_root, text, arguments.speed, output)
                origin = "generated by run_demo.py"
            raw = inspect_audio(output)
            if raw["sample_rate"] != model["sample_rate"]:
                raise ValueError(f"Unexpected native sample rate for {name}")
            current["samples"][name] = {
                "input_key": key, "origin": origin, "engine": "sherpa-onnx", "model": voice["model"],
                "preset": voice["preset"], "speaker_id": voice["speaker_id"], "speed": arguments.speed,
                "language": "hi", "raw_audio": raw, **timing,
                "real_time_factor": timing["inference_seconds_including_load"] / raw["duration_seconds"],
            }
        save_json(manifest_path, current)


def export() -> None:
    manifest = json.loads((ROOT / "generation_manifest.json").read_text())
    if manifest["reference_sha256"] != digest(ROOT / "reference.txt"):
        raise ValueError("Reference text changed; rerun synthesis before exporting")
    results = {"target_lufs": -19, "maximum_true_peak_dbtp": -1.0,
               "wav": "Mono PCM24 at each model's native rate",
               "mp3": "Mono 192kbps at 44.1kHz; delivery resampling adds no model fidelity",
               "files": {}}
    for name in VOICES:
        raw = ROOT / f"{name}.wav"
        entry = manifest["samples"][name]
        if digest(raw) != entry["raw_audio"]["sha256"]:
            raise ValueError(f"Raw output changed since generation manifest: {name}")
        wav = ROOT / f"hindi_{name}.wav"
        mp3 = wav.with_suffix(".mp3")
        native_rate = sf.info(raw).samplerate
        before = measure_loudness(raw)
        filter_value = (
            "loudnorm=I=-19:TP=-1.2:LRA=11:linear=true:"
            f"measured_I={before['input_i']}:measured_TP={before['input_tp']}:"
            f"measured_LRA={before['input_lra']}:measured_thresh={before['input_thresh']}:"
            f"offset={before['target_offset']}"
        )
        execute(["ffmpeg", "-hide_banner", "-y", "-i", str(raw), "-af", filter_value,
                 "-ac", "1", "-ar", str(native_rate), "-c:a", "pcm_s24le",
                 "-metadata", "comment=Synthetic Hindi voice; local VoiceStudio repository inference", str(wav)])
        gain = 0.0
        for _ in range(4):
            execute(["ffmpeg", "-hide_banner", "-y", "-i", str(wav), "-af", f"volume={gain}dB",
                     "-ar", "44100", "-ac", "1", "-c:a", "libmp3lame", "-b:a", "192k",
                     "-metadata", "comment=Synthetic Hindi voice; local VoiceStudio repository inference", str(mp3)])
            mp3_loudness = measure_loudness(mp3)
            if mp3_loudness["input_tp"] <= -1.0:
                break
            gain -= mp3_loudness["input_tp"] + 1.2
        for path in [wav, mp3]:
            metrics = inspect_audio(path)
            metrics["loudness"] = mp3_loudness if path == mp3 else measure_loudness(path)
            metrics["playable_decode_passed"] = True
            metrics["true_peak_passed"] = metrics["loudness"]["input_tp"] <= -1.0
            if not metrics["true_peak_passed"] or metrics["full_scale_samples"]:
                raise ValueError(f"Export peak validation failed: {path.name}")
            results["files"][path.name] = metrics
        print(f"Exported and measured {name}", flush=True)
    save_json(ROOT / "export_results.json", results)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    cache = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "voicestudio-models"
    parser.add_argument("--model-dir", type=Path, default=Path(os.environ.get("HINDI_MODEL_DIR", cache)))
    parser.add_argument("--speed", type=float, default=SPEED)
    parser.add_argument("--force", action="store_true", help="Regenerate all four samples using real local inference")
    parser.add_argument("--adopt-existing", action="store_true", help="Adopt the supplied raw baseline and recorded measurements")
    parser.add_argument("--export-only", action="store_true", help="Validate and master existing manifest-matched WAVs without model files")
    arguments = parser.parse_args()
    if arguments.export_only and (arguments.force or arguments.adopt_existing):
        parser.error("--export-only cannot be combined with generation options")
    if not 0.5 <= arguments.speed <= 2:
        parser.error("--speed must be between 0.5 and 2")
    if not arguments.export_only:
        generate(arguments, arguments.model_dir.expanduser().resolve())
    export()


if __name__ == "__main__":
    main()
