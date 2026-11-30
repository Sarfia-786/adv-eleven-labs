# Hindi voice comparison

Four Hindi samples were generated locally with VoiceStudio's Sherpa-ONNX backend. They use the same Hindi passage in `reference.txt`, speed `0.96`, and licensed preset voices. Speech synthesis uses local model inference.

| Sample | Preset | Native rate | Duration | Measured inference including model load | Real-time factor |
| --- | --- | --- | --- | --- | --- |
| Kokoro female | `hf_alpha`, speaker 31 | 24,000 Hz | 45.251 s | 39.284 s | 0.868 |
| Kokoro male | `hm_omega`, speaker 33 | 24,000 Hz | 45.565 s | 38.846 s | 0.853 |
| Piper female | Priyamvada, speaker 0 | 22,050 Hz | 44.929 s | 5.128 s | 0.114 |
| Piper male | Pratham, speaker 0 | 22,050 Hz | 36.109 s | 4.067 s | 0.113 |

The machine exposes five AMD EPYC 9V74 CPU cores and approximately 33 GiB RAM. Inference ran on CPU. These measurements describe this passage and machine. Subjective listening and transcription findings belong in `asr_results.json` and its accompanying report.

**Audio files**

Use the `hindi_*.mp3` files for convenient playback. Their matching `hindi_*.wav` files are mono PCM24 at the native model sample rate. The original `kokoro_*.wav` and `piper_*.wav` preserve the float32 model output for evaluation.

The exports target −19 LUFS mono and a true peak ceiling below −1 dBTP. Measured WAV loudness ranges from −19.04 to −19.00 LUFS. MP3 loudness ranges from −19.30 to −19.27 LUFS. All eight exports decoded successfully with zero nonfinite or full-scale samples. Complete measurements and SHA256 hashes are in `export_results.json`.

MP3 delivery uses 44.1 kHz and 192 kbps. MPEG-1's supported sample rates allow this bitrate. Resampling adds no model fidelity.

**Reproduce with the repository environment**

Run these commands from the repository root. Python 3.11, `uv`, and `ffmpeg` must be available.

```bash
uv sync --locked --python 3.11 --no-group cuda --group cpu
ffmpeg -version
```

The following download commands use the official Sherpa-ONNX release exports. The SHA256 values were recorded from the HTTPS downloads used in this comparison. They identify the exact downloaded archives. The release tag can be updated upstream, so compare hashes before unpacking a replacement.

```bash
export HINDI_MODEL_DIR="${XDG_CACHE_HOME:-$HOME/.cache}/voicestudio-models"
mkdir -p "$HINDI_MODEL_DIR"
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2 -o "$HINDI_MODEL_DIR/kokoro-multi-lang-v1_0.tar.bz2"
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-hi_IN-priyamvada-medium.tar.bz2 -o "$HINDI_MODEL_DIR/vits-piper-hi_IN-priyamvada-medium.tar.bz2"
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-hi_IN-pratham-medium.tar.bz2 -o "$HINDI_MODEL_DIR/vits-piper-hi_IN-pratham-medium.tar.bz2"
uv run --no-sync python - <<'PY'
import hashlib
import json
import os
from pathlib import Path
import tarfile

root = Path(os.environ["HINDI_MODEL_DIR"])
inventory = json.loads(Path("artifacts/hindi-voice-demo/model_inventory.json").read_text())
for model in inventory["models"].values():
    archive = root / (model["directory"] + ".tar.bz2")
    result = hashlib.sha256()
    with archive.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(block)
    if result.hexdigest() != model["archive_sha256"]:
        raise RuntimeError(f"Archive checksum mismatch: {archive}")
    with tarfile.open(archive) as bundle:
        bundle.extractall(root, filter="data")
PY
```

Review the licence files below, then generate and export all four samples with actual repository inference.

```bash
uv run --no-sync python artifacts/hindi-voice-demo/run_demo.py --force
```

The CLI defaults to `$HINDI_MODEL_DIR`, or the user's `voicestudio-models` cache directory. `--model-dir /path/to/models` overrides that location. Model weights stay outside the checkout. `--force` regenerates the raw samples and records new measured times. The repository's `ensure_engine_accepted` check and `mark_synthetic` provenance function run during synthesis. Its standalone data and cache directories live beside the selected models. Existing `OMNIVOICE_DATA_DIR` and `XDG_CACHE_HOME` bindings take precedence.

A regular rerun reuses each hash-matched successful sample. Its input key includes the spoken text, graph SHA256, Kokoro voice table SHA256, voice identifier, language and speed. An edited input generates a fresh sample.

```bash
uv run --no-sync python artifacts/hindi-voice-demo/run_demo.py
```

To re-export the supplied raw WAVs without downloading model weights, use their matching manifest.

```bash
uv run --no-sync python artifacts/hindi-voice-demo/run_demo.py --export-only
```

The initial current-instance raw WAVs were adopted using `--adopt-existing` with the local model root supplied through `--model-dir`. Their hashes, measured inference times and source measurement-file hashes are retained in `generation_manifest.json`. Adoption validates the raw files against those recorded durations and sample rates. Future generation and adoption are distinguished in the manifest.

**Reproduce the Hindi transcription audit**

The app environment pins Sherpa-ONNX 1.13.6. Its Whisper UTF-8 BPE path produced invalid Hindi transcript handling in the first audit. The audit uses a separate Sherpa-ONNX 2.0.3 environment and multilingual Whisper small. These commands keep its dependencies isolated from the application.

```bash
uv venv --python 3.11 "$HINDI_MODEL_DIR/../hindi-asr-venv"
uv pip install --python "$HINDI_MODEL_DIR/../hindi-asr-venv/bin/python" sherpa-onnx==2.0.3 numpy==2.2.6 soundfile==0.14.0
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-small.tar.bz2 -o "$HINDI_MODEL_DIR/sherpa-onnx-whisper-small.tar.bz2"
uv run --no-sync python - <<'PY'
import hashlib
import os
from pathlib import Path
import tarfile

root = Path(os.environ["HINDI_MODEL_DIR"])
archive = root / "sherpa-onnx-whisper-small.tar.bz2"
result = hashlib.sha256()
with archive.open("rb") as stream:
    for block in iter(lambda: stream.read(1024 * 1024), b""):
        result.update(block)
expected = "486a46afbb7ba798507190ffe02fea2dd726049af212e774537efac6afb210a6"
if result.hexdigest() != expected:
    raise RuntimeError("Whisper-small archive checksum mismatch")
with tarfile.open(archive) as bundle:
    bundle.extractall(root, filter="data")
PY
"$HINDI_MODEL_DIR/../hindi-asr-venv/bin/python" artifacts/hindi-voice-demo/transcribe_hindi.py --model "$HINDI_MODEL_DIR/sherpa-onnx-whisper-small" --model-name small --threads 2
```

The ASR script audits all four original raw WAVs against the same Hindi reference. It records its model/runtime configuration, window coverage, transcripts and word-error measurements in `asr_results.json`. Automatic transcript comparisons measure recognition consistency. Subjective naturalness requires listening.

**Models, licences and provenance**

Kokoro is the 82-million-parameter v1.0 model from `hexgrad/Kokoro-82M`, exported by Sherpa-ONNX. Its bundled model licence is Apache-2.0. The exact graph and voice-table hashes are recorded in `model_inventory.json`. The original Hugging Face commit revision was absent from this release export's metadata. [Kokoro model](https://huggingface.co/hexgrad/Kokoro-82M)

Piper's Priyamvada and Pratham cards identify the Hindi training dataset and specify CC BY-NC-SA 4.0. These comparison samples are for noncommercial evaluation under those published restrictions. The model cards are copied under `model_cards/`. Their parameter counts were unverified. [Piper voice catalogue](https://huggingface.co/rhasspy/piper-voices/tree/main/hi/hi_IN)

Bundled eSpeak data and the eSpeak runtime have separate GPL-3.0 terms. The Sherpa-ONNX runtime has its own Apache-2.0 licence. Copies are in `model_cards/`; the Kokoro model licence does not describe every bundled component. [eSpeak licence](https://github.com/espeak-ng/espeak-ng/blob/master/COPYING) · [Sherpa-ONNX licence](https://github.com/k2-fsa/sherpa-onnx/blob/master/LICENSE)

The repository provenance function attempted AudioSeal insertion in the original runs. Hugging Face checkpoint access was blocked, and the existing repository fallback passed through the original audio. Invisible watermark insertion therefore remains unverified for these samples. Exports include synthetic-audio metadata. The original run logs retain the failed checkpoint request.

The raw inference measurements are in `kokoro_measurements.json` and `piper_measurements.json`. `generation_manifest.json` preserves per-sample timings, real-time factors and input/output hashes. `export_results.json` records actual exported loudness, peaks, durations, formats and file sizes. Speech speed, preset identity and local inference were exercised. Voice cloning, voice design and emotion control were outside this comparison.
