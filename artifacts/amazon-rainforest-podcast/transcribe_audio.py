#!/usr/bin/env python3
"""Local, resumable Whisper English audit of generated podcast turns.

Uses the installed sherpa-onnx runtime and the same from_whisper constructor
as backend/services/sherpa_dictation.py, with explicit local archive paths.
No audio is uploaded. WER is an ASR comparison, not a listening score.
"""

from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import resource
import time
import unicodedata

import numpy as np
from num2words import num2words
import sherpa_onnx
import soundfile as sf


ROOT = Path(__file__).resolve().parent
CACHE_ROOT = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")).expanduser()
MODEL_ROOT = Path(os.environ.get(
    "PODCAST_MODEL_DIR", CACHE_ROOT / "voicestudio-podcast" / "models"
)).expanduser()
DEFAULT_MODEL = MODEL_ROOT / "sherpa-onnx-whisper-tiny.en"


def file_hash(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def words(text: str) -> list[str]:
    normalized = unicodedata.normalize("NFKD", text.lower().replace("’", "'"))
    normalized = "".join(char for char in normalized if not unicodedata.combining(char))
    normalized = re.sub(r"\b\d+(?:\.\d+)?\b", lambda match: num2words(match.group()), normalized)
    normalized = normalized.replace("'", "")
    return re.findall(r"[a-z]+", normalized)


def compare(reference: str, hypothesis: str) -> dict:
    expected, recognized = words(reference), words(hypothesis)
    distances = [[0] * (len(recognized) + 1) for _ in range(len(expected) + 1)]
    for row in range(len(expected) + 1):
        distances[row][0] = row
    for column in range(len(recognized) + 1):
        distances[0][column] = column
    for row, expected_word in enumerate(expected, 1):
        for column, recognized_word in enumerate(recognized, 1):
            distances[row][column] = min(
                distances[row - 1][column] + 1,
                distances[row][column - 1] + 1,
                distances[row - 1][column - 1] + (expected_word != recognized_word),
            )
    row, column = len(expected), len(recognized)
    operations = []
    while row or column:
        if row and column and expected[row - 1] == recognized[column - 1]:
            row, column = row - 1, column - 1
        elif row and column and distances[row][column] == distances[row - 1][column - 1] + 1:
            operations.append({"operation": "substitution", "reference": expected[row - 1], "hypothesis": recognized[column - 1]})
            row, column = row - 1, column - 1
        elif row and distances[row][column] == distances[row - 1][column] + 1:
            operations.append({"operation": "deletion", "reference": expected[row - 1], "hypothesis": ""})
            row -= 1
        else:
            operations.append({"operation": "insertion", "reference": "", "hypothesis": recognized[column - 1]})
            column -= 1
    operations.reverse()
    counts = {name: sum(item["operation"] == name for item in operations)
              for name in ("substitution", "deletion", "insertion")}
    return {"reference_words": len(expected), "hypothesis_words": len(recognized),
            **counts, "errors": len(operations),
            "wer": len(operations) / len(expected) if expected else None,
            "operations": operations}


def write_json(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")
    temporary.replace(path)


def unexpected_repetitions(reference: str, hypothesis: str) -> dict[str, int]:
    expected, recognized = words(reference), words(hypothesis)
    expected_pairs = Counter(word for previous, word in zip(expected, expected[1:]) if word == previous)
    recognized_pairs = Counter(word for previous, word in zip(recognized, recognized[1:]) if word == previous)
    return dict(recognized_pairs - expected_pairs)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, default=DEFAULT_MODEL)
    parser.add_argument("--model-name", choices=["tiny.en", "base.en"], default="tiny.en")
    parser.add_argument("--input", type=Path, help="Audit one WAV instead of all available turns")
    parser.add_argument("--reference", help="Reference words for --input")
    parser.add_argument("--output", type=Path, default=ROOT / "transcription_results.json")
    parser.add_argument("--limit", type=int, help="Audit at most this many available turns")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    if args.input:
        if not args.reference:
            parser.error("--input requires --reference")
        jobs = [{"id": "single", "speaker": None, "text": args.reference,
                 "path": args.input.resolve()}]
        expected_turns = 1
    else:
        dialogue = json.loads((ROOT / "dialogue.json").read_text())
        expected_turns = len(dialogue)
        jobs = [{**turn, "path": ROOT / "segments" / f"turn_{int(turn['id']):04d}.wav"}
                for turn in dialogue]
        jobs = [turn for turn in jobs if turn["path"].is_file()]
        if args.limit:
            jobs = jobs[:args.limit]
    if not jobs:
        raise SystemExit("No generated WAV segments found. No ASR check was performed.")

    files = {role: args.model / f"{args.model_name}-{filename}" for role, filename in {
        "encoder": "encoder.onnx", "decoder": "decoder.onnx",
        "tokens": "tokens.txt"}.items()}
    model_sha256 = {role: file_hash(path) for role, path in files.items()}
    model_signature = json.dumps(model_sha256, sort_keys=True)
    previous = json.loads(args.output.read_text()) if args.output.exists() else {}
    cached = {str(row["id"]): row for row in previous.get("turns", [])}
    if previous.get("model_signature") != model_signature:
        cached = {}

    started = time.perf_counter()
    cpu_started = time.process_time()
    recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
        **{key: str(path) for key, path in files.items()},
        num_threads=args.threads, provider="cpu", language="en", task="transcribe",
    )
    load_seconds = time.perf_counter() - started
    results = []
    cached_count = 0
    for job in jobs:
        audio_hash = file_hash(job["path"])
        old = cached.get(str(job["id"]))
        if old and old.get("audio_sha256") == audio_hash and old.get("reference") == job["text"]:
            results.append(old)
            cached_count += 1
            continue
        audio, sample_rate = sf.read(job["path"], dtype="float32", always_2d=True)
        audio = audio.mean(axis=1)
        if not len(audio) or not np.isfinite(audio).all():
            raise ValueError(f"Invalid input audio at {job['path']}")
        turn_started = time.perf_counter()
        stream = recognizer.create_stream()
        stream.accept_waveform(sample_rate, audio)
        recognizer.decode_stream(stream)
        hypothesis = stream.result.text.strip()
        row = {"id": job["id"], "speaker": job.get("speaker"),
               "file": str(job["path"].relative_to(ROOT)) if job["path"].is_relative_to(ROOT) else str(job["path"]),
               "audio_sha256": audio_hash, "reference": job["text"],
               "hypothesis": hypothesis, "duration_seconds": len(audio) / sample_rate,
               "decode_seconds": time.perf_counter() - turn_started,
               **compare(job["text"], hypothesis)}
        results.append(row)
        # Durable progress allows a retry to skip successful transcription.
        write_json(args.output, {"status": "in_progress", "model_signature": model_signature,
                                "expected_turns": expected_turns, "turns": results})
        print(json.dumps({"turn": job["id"], "wer": row["wer"],
                          "text": hypothesis}), flush=True)

    total_words = sum(row["reference_words"] for row in results)
    total_errors = sum(row["errors"] for row in results)
    repetitions = []
    for row in results:
        repeated = unexpected_repetitions(row["reference"], row["hypothesis"])
        if repeated:
            repetitions.append({"id": row["id"], "words": repeated})
    result = {
        "status": "complete" if len(results) == expected_turns else "partial",
        "model": f"OpenAI Whisper {args.model_name}, sherpa-onnx float32 ONNX conversion",
        "model_source": f"https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-{args.model_name}.tar.bz2",
        "model_license": "MIT (Whisper)", "model_signature": model_signature,
        "model_sha256": model_sha256, "runtime_version": sherpa_onnx.__version__,
        "provider": "cpu", "threads": args.threads, "expected_turns": expected_turns,
        "evaluated_turns": len(results), "cached_turns_this_run": cached_count,
        "reference_words": total_words, "errors": total_errors,
        "substitutions": sum(row["substitution"] for row in results),
        "deletions": sum(row["deletion"] for row in results),
        "insertions": sum(row["insertion"] for row in results),
        "word_error_rate": total_errors / total_words,
        "word_accuracy_one_minus_wer": 1 - total_errors / total_words,
        "audio_seconds_evaluated": sum(row["duration_seconds"] for row in results),
        "decode_seconds_total": sum(row["decode_seconds"] for row in results),
        "model_load_seconds_this_run": load_seconds,
        "wall_seconds_this_run": time.perf_counter() - started,
        "cpu_seconds_this_run": time.process_time() - cpu_started,
        "peak_process_ram_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024,
        "asr_unexpected_adjacent_repetitions": repetitions,
        "normalization": "Lowercase, accents/punctuation removed, apostrophes removed within words, digits expanded with num2words, hyphens split. Levenshtein word alignment, deterministic substitution/deletion/insertion tie order.",
        "limitations": f"Whisper {args.model_name} errors include recognition mistakes. WER measures this model's agreement with the reference and cannot establish naturalness, speaker identity, pronunciation correctness, or perceived quality. No subjective listening score was measured.",
        "turns": results,
    }
    write_json(args.output, result)
    if not args.input:
        transcript_path = (ROOT / "asr_transcript.txt" if args.output.name == "transcription_results.json"
                           else args.output.with_suffix(".txt"))
        transcript_path.write_text("\n\n".join(
            f"{row['id']} {row['speaker']}\n{row['hypothesis']}" for row in results) + "\n")
    print(json.dumps({key: value for key, value in result.items() if key != "turns"}, indent=2))


if __name__ == "__main__":
    main()
