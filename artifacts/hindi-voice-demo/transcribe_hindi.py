#!/usr/bin/env python3
"""Audit local Hindi voice samples with multilingual Whisper.

Speech stays on this machine. The sherpa-onnx Whisper recognizer is configured
for Hindi transcription, using full-precision local ONNX model files.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import tempfile
import time
import unicodedata

import numpy as np
import sherpa_onnx
import soundfile as sf


ROOT = Path(__file__).resolve().parent
MODELS_ROOT = Path(os.environ.get("HINDI_MODEL_DIR", Path.home() / ".cache" / "voicestudio" / "models")).expanduser()
MODEL_RELEASE = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models"
CANDIDATES = ("kokoro_female.wav", "kokoro_male.wav", "piper_female.wav", "piper_male.wav")
PIPELINE_VERSION = "hi-unicode-windows-v3"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def tokenize(text: str) -> list[str]:
    """Keep Devanagari letters, vowel signs and combining marks intact."""
    normalized = unicodedata.normalize("NFC", text).lower()
    normalized = "".join(
        " " if unicodedata.category(character).startswith(("P", "S")) else character
        for character in normalized
    )
    return normalized.split()


def script_counts(text: str) -> dict[str, int]:
    return {
        "devanagari_codepoints": sum("\u0900" <= character <= "\u097f" for character in text),
        "arabic_codepoints": sum("\u0600" <= character <= "\u06ff" for character in text),
    }


def word_errors(reference: str, hypothesis: str) -> dict:
    expected = tokenize(reference)
    recognized = tokenize(hypothesis)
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
    return {
        "reference_words": len(expected), "hypothesis_words": len(recognized),
        "substitutions": sum(item["operation"] == "substitution" for item in operations),
        "deletions": sum(item["operation"] == "deletion" for item in operations),
        "insertions": sum(item["operation"] == "insertion" for item in operations),
        "errors": len(operations),
        "word_error_rate": len(operations) / len(expected) if expected else None,
        "operations": operations,
    }


def save(path: Path, value: dict) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def quiet_boundary(samples: np.ndarray, sample_rate: int, start: int, end: int) -> int:
    quiet_window = max(1, int(0.10 * sample_rate))
    hop = max(1, int(0.05 * sample_rate))
    candidates = range(start, end - quiet_window, hop)
    quietest = min(candidates, key=lambda position: float(np.mean(
        samples[position:position + quiet_window].astype(np.float64) ** 2)))
    return quietest + quiet_window // 2


def audio_windows(samples: np.ndarray, sample_rate: int) -> list[tuple[int, int]]:
    """Cover every sample within Whisper's audio and text context limits."""
    maximum = int(6 * sample_rate)
    minimum = int(4 * sample_rate)
    start = 0
    windows = []
    while len(samples) - start > maximum:
        end = quiet_boundary(samples, sample_rate, start + minimum, start + maximum)
        windows.append((start, end))
        start = end
    windows.append((start, len(samples)))
    return windows


def decode_window(recognizer, samples: np.ndarray, sample_rate: int,
                  start: int, end: int) -> list[dict]:
    stream = recognizer.create_stream()
    stream.set_option("max_tokens_per_second", "30")
    stream.accept_waveform(sample_rate, samples[start:end])
    started = time.perf_counter()
    # Capture native decoder warnings, which bypass Python's stderr wrapper.
    with tempfile.TemporaryFile() as messages:
        saved_stderr = os.dup(2)
        try:
            os.dup2(messages.fileno(), 2)
            recognizer.decode_stream(stream)
        finally:
            os.dup2(saved_stderr, 2)
            os.close(saved_stderr)
        messages.seek(0)
        native_messages = messages.read().decode("utf-8", errors="replace")
    result = stream.result
    # Read the combined text. Individual byte-BPE token strings can contain
    # incomplete UTF-8 characters and fail conversion to a Python string.
    hypothesis = unicodedata.normalize("NFC", result.text.strip())
    return [{"start_seconds": start / sample_rate, "end_seconds": end / sample_rate,
             "decode_seconds": time.perf_counter() - started, "reported_language": result.lang,
             "token_limit_detected": "decode stopped at the token limit" in native_messages,
             "hypothesis": hypothesis}]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Override the local directory for the selected model")
    parser.add_argument("--model-name", choices=["base", "small"], default="small")
    parser.add_argument("--reference", type=Path, default=ROOT / "reference.txt")
    parser.add_argument("--input", type=Path, nargs="+", help="Explicit candidate WAVs to audit")
    parser.add_argument("--output", type=Path, default=ROOT / "asr_results.json")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    if sherpa_onnx.__version__ == "1.13.6":
        raise SystemExit(
            "sherpa-onnx 1.13.6 corrupts partial UTF-8 tokens in this Hindi audit. "
            "Run this script with the validated sherpa-onnx 2.0.3 runtime in an isolated environment."
        )
    reference = args.reference.read_text(encoding="utf-8").strip()
    if not tokenize(reference):
        raise SystemExit("The reference contains no words. No ASR check was performed.")
    expected_files = args.input or [ROOT / candidate for candidate in CANDIDATES]
    inputs = [path for path in expected_files if path.is_file()]
    missing = [path.name for path in expected_files if not path.is_file()]
    if not inputs:
        raise SystemExit("No candidate WAV files exist. No ASR check was performed.")

    model_directory = args.model or MODELS_ROOT / f"sherpa-onnx-whisper-{args.model_name}"
    model_files = {role: model_directory / f"{args.model_name}-{filename}" for role, filename in {
        "encoder": "encoder.onnx", "decoder": "decoder.onnx", "tokens": "tokens.txt"}.items()}
    model_hashes = {role: sha256(path) for role, path in model_files.items()}
    previous = json.loads(args.output.read_text(encoding="utf-8")) if args.output.exists() else {}
    model_label = f"OpenAI Whisper {args.model_name} multilingual, full-precision ONNX conversion"
    diagnostics = previous.get("diagnostic_attempts", [])
    if previous.get("asr_model") and previous["asr_model"] != model_label:
        diagnostics.append({key: value for key, value in previous.items() if key != "diagnostic_attempts"})
    cached = {row["file"]: row for row in previous.get("candidates", [])}
    cached_unassessed = {row["file"]: row for row in previous.get("unassessed_candidates", [])}
    if (previous.get("model_sha256") != model_hashes
            or previous.get("audit_pipeline_version") != PIPELINE_VERSION
            or previous.get("runtime_version") != sherpa_onnx.__version__):
        cached = {}
        cached_unassessed = {}

    started = time.perf_counter()
    cpu_started = time.process_time()
    recognizer = sherpa_onnx.OfflineRecognizer.from_whisper(
        **{role: str(path) for role, path in model_files.items()},
        language="hi", task="transcribe", num_threads=args.threads, provider="cpu",
    )
    model_load_seconds = time.perf_counter() - started
    rows = []
    unassessed = []
    cached_count = 0
    for path in inputs:
        audio_hash = sha256(path)
        failed = cached_unassessed.get(path.name)
        if failed and failed.get("audio_sha256") == audio_hash and failed.get("reference") == reference:
            unassessed.append(failed)
            continue
        old = cached.get(path.name)
        if old and old.get("audio_sha256") == audio_hash and old.get("reference") == reference:
            rows.append(old)
            cached_count += 1
            continue
        samples, sample_rate = sf.read(path, dtype="float32", always_2d=True)
        samples = samples.mean(axis=1)
        if not len(samples) or not np.isfinite(samples).all():
            raise ValueError(f"Invalid audio in {path.name}")
        decode_started = time.perf_counter()
        chunks = []
        for start, end in audio_windows(samples, sample_rate):
            chunks.extend(decode_window(recognizer, samples, sample_rate, start, end))
        hypothesis = " ".join(chunk["hypothesis"] for chunk in chunks).strip()
        counts = script_counts(hypothesis)
        decode_seconds = time.perf_counter() - decode_started
        duration = len(samples) / sample_rate
        row = {
            "file": path.name, "audio_sha256": audio_hash, "reference": reference,
            "hypothesis": hypothesis, "sample_rate": sample_rate,
            "duration_seconds": duration, "decode_seconds": decode_seconds,
            "asr_real_time_factor": decode_seconds / duration,
            "audio_coverage_seconds": sum(chunk["end_seconds"] - chunk["start_seconds"] for chunk in chunks),
            "hypothesis_script_counts": counts,
            "script_matches_devanagari_reference": counts["devanagari_codepoints"] > counts["arabic_codepoints"],
            "chunks": chunks,
            "asr_window_policy": "Contiguous windows of at most six seconds, with quiet cut points",
            **word_errors(reference, hypothesis),
        }
        if any(chunk.get("token_limit_detected", False) for chunk in chunks):
            reason = "Whisper reached its token budget in a short Hindi window. The transcript may be truncated, so WER is excluded."
            diagnostics.append({"asr_model": model_label, "runtime_version": sherpa_onnx.__version__,
                                "reason": reason, "candidate": row})
            unassessed.append({"file": path.name, "audio_sha256": audio_hash, "reference": reference,
                               "duration_seconds": duration, "reason": reason})
            print(json.dumps({"file": path.name, "status": "unassessed", "reason": reason}), flush=True)
            continue
        rows.append(row)
        save(args.output, {"status": "in_progress", "model_sha256": model_hashes,
                           "asr_model": model_label, "diagnostic_attempts": diagnostics,
                           "runtime_version": sherpa_onnx.__version__,
                           "unassessed_candidates": unassessed,
                           "audit_pipeline_version": PIPELINE_VERSION, "candidates": rows})
        print(json.dumps({"file": path.name, "word_error_rate": row["word_error_rate"],
                          "hypothesis": hypothesis}, ensure_ascii=False), flush=True)

    peak_ram = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * 1024
    result = {
        "status": "partial" if missing or unassessed else "complete",
        "audit_pipeline_version": PIPELINE_VERSION,
        "asr_model": model_label,
        "asr_model_source": f"{MODEL_RELEASE}/sherpa-onnx-whisper-{args.model_name}.tar.bz2",
        "asr_model_license": "MIT (Whisper weights)",
        "runtime": "sherpa-onnx", "runtime_version": sherpa_onnx.__version__,
        "unicode_runtime_note": "Runtime 1.13.6 deleted partial UTF-8 tokens during Whisper result conversion. ASR uses isolated 2.0.3, whose upstream fix concatenates tokens before Unicode normalization.",
        "unicode_fix_source": "https://github.com/k2-fsa/sherpa-onnx/blob/v2.0.3/sherpa-onnx/csrc/offline-recognizer-whisper-impl.h",
        "model_sha256": model_hashes, "language": "hi", "task": "transcribe",
        "provider": "cpu", "num_threads": args.threads,
        "max_tokens_per_second": 30,
        "reference_file": args.reference.name, "reference_sha256": sha256(args.reference),
        "reference_word_count": len(tokenize(reference)),
        "evaluated_candidate_count": len(rows), "missing_expected_candidates": missing,
        "unassessed_candidates": unassessed,
        "attempted_candidate_count": len(rows) + len(unassessed),
        "cached_candidates_this_run": cached_count,
        "diagnostic_attempts": diagnostics,
        "audio_seconds_evaluated": sum(row["duration_seconds"] for row in rows),
        "decode_seconds_total": sum(row["decode_seconds"] for row in rows),
        "model_load_seconds_this_run": model_load_seconds,
        "wall_seconds_this_run": time.perf_counter() - started,
        "cpu_seconds_this_run": time.process_time() - cpu_started,
        "peak_process_ram_bytes_this_run": peak_ram,
        "normalization": "Unicode NFC, lowercase, Unicode punctuation and symbols replaced with spaces, whitespace tokenization. Devanagari vowel signs, combining marks, letters and digits are preserved. Standard Levenshtein S/D/I word alignment, with substitution/deletion/insertion tie order.",
        "segmentation": "Fresh decodes use contiguous windows of at most six seconds, with the lowest-energy 100ms cut point between four and six seconds and a 30-token-per-second budget. Previously successful cached transcripts retain their recorded window boundaries. The earlier male token-limit failure is preserved in diagnostic_attempts. Different window boundaries can affect ASR scores.",
        "limitations": "This multilingual ASR model makes recognition mistakes. Hindi spelling variants, word boundaries, loanwords and phonetic spellings can increase WER despite intelligible speech. Cross-script hypotheses make direct Devanagari WER unsuitable for judging intelligibility. WER measures agreement with the written reference, not naturalness, accent authenticity, voice quality or a subjective listening score.",
        "candidates": rows,
    }
    save(args.output, result)
    transcript_text = "\n\n".join(
        f"{row['file']}\nWER {row['word_error_rate']:.6f}\n{row['hypothesis']}" for row in rows
    )
    transcript_text += "\n\n" + "\n\n".join(
        f"{row['file']}\nASR unassessed\n{row['reason']}" for row in unassessed)
    args.output.with_suffix(".txt").write_text(transcript_text.strip() + "\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in result.items() if key != "candidates"},
                     indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
