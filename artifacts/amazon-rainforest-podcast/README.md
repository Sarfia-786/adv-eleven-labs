# Inside the Amazon

**Inside the Amazon: The Living Heart of Earth** is an original conversation between fictional speakers Alex and Maya. Speech is generated locally through VoiceStudio's existing Sherpa-ONNX adapter and audiobook rendering core. The cinematic atmosphere and music are original procedural synthesis.

## Playback

- [Download the clean MP3](amazon_rainforest_clean.mp3) for the mastered voices.
- [Download the cinematic MP3](amazon_rainforest_cinematic.mp3) with quiet synthetic rainforest atmosphere and opening and closing music.
- [Download the clean WAV](amazon_rainforest_clean.wav) or [cinematic WAV](amazon_rainforest_cinematic.wav) for stereo 48 kHz PCM24 exports.
- `raw_conversation.wav` and `segments/` preserve native 22,050 Hz model output as mono float WAVs. Resampling the masters adds no model fidelity.
- `voice_alex_preview.wav` and `voice_maya_preview.wav` provide short auditions. Additional speed auditions and model comparisons are saved in their respective folders.

Audio files are stored with Git LFS. On GitHub, open an audio file and use its raw download control. From a clone with Git LFS installed, fetch the final audio and top-level previews with these commands.

```bash
git lfs install
git lfs pull --include='artifacts/amazon-rainforest-podcast/*.mp3,artifacts/amazon-rainforest-podcast/*.wav'
```

For the retained turn audio and generation caches used by resume and transcription checks, fetch the complete artifact tree with `git lfs pull --include='artifacts/amazon-rainforest-podcast/**'`.

## Voices and licensing

Alex uses the US English male **Piper Ryan high** preset. Its model card identifies the RyanSpeech dataset under **CC BY-NC-SA 4.0**. This project uses it for the requested noncommercial evaluation. Maya uses the UK English female **Piper Cori high** preset, whose card identifies public-domain LibriVox recordings. Both are fixed presets. Model cards and exact downloaded model hashes are recorded in `model_inventory.json` and `model_cards/`.

Treat the Ryan-based episode as a noncommercial evaluation artifact. The archived cards describe dataset terms. They provide the available licensing evidence for this evaluation and do not establish a general commercial grant. No model weights are included in this artifact folder.

## Reproduce

Use a checkout containing this directory and run the commands from the repository root. The recorded evaluation used repository commit `fcd54f246fd4b1588768b80acb6675325ab56c3a`. The helper scripts resolve repository files relative to their own location. Python 3.11, uv, FFmpeg, curl, and tar are required. The shell examples support Linux and macOS. In an isolated cloud task, use the existing checkout. Create a Git worktree only when explicitly requested.

Choose a writable runtime directory for models, Python installations, caches, and application data. Its default is under your home cache. To use another disk or a restricted cloud workspace, set `PODCAST_RUNTIME_DIR` before this block. `PODCAST_MODEL_DIR` and `PODCAST_DATA_DIR` also accept independent locations.

```bash
export PODCAST_RUNTIME_DIR="${PODCAST_RUNTIME_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/voicestudio-podcast}"
export PODCAST_MODEL_DIR="${PODCAST_MODEL_DIR:-$PODCAST_RUNTIME_DIR/models}"
export PODCAST_DATA_DIR="${PODCAST_DATA_DIR:-$PODCAST_RUNTIME_DIR/app-data}"
export UV_CACHE_DIR="${UV_CACHE_DIR:-$PODCAST_RUNTIME_DIR/uv-cache}"
export UV_PYTHON_INSTALL_DIR="${UV_PYTHON_INSTALL_DIR:-$PODCAST_RUNTIME_DIR/python}"
export XDG_CACHE_HOME="${XDG_CACHE_HOME:-$PODCAST_RUNTIME_DIR/cache}"
export HF_HOME="${HF_HOME:-$PODCAST_RUNTIME_DIR/huggingface}"
export UV_SYSTEM_CERTS=1
export OMP_NUM_THREADS=2
export OPENBLAS_NUM_THREADS=1
mkdir -p "$PODCAST_MODEL_DIR" "$PODCAST_DATA_DIR" "$UV_CACHE_DIR" "$UV_PYTHON_INSTALL_DIR" "$XDG_CACHE_HOME" "$HF_HOME"
uv sync --locked --python 3.11 --no-group cuda --group cpu
ffmpeg -version
```

Download the two selected speech models from the official Sherpa release distribution. Verify the exact archived bytes against the retained inventory before unpacking.

```bash
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-ryan-high.tar.bz2 -o "$PODCAST_MODEL_DIR/vits-piper-en_US-ryan-high.tar.bz2"
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_GB-cori-high.tar.bz2 -o "$PODCAST_MODEL_DIR/vits-piper-en_GB-cori-high.tar.bz2"
.venv/bin/python - <<'PYCODE'
import hashlib
import json
import os
from pathlib import Path

base = Path(os.environ['PODCAST_MODEL_DIR']).expanduser()
inventory = json.loads(Path('artifacts/amazon-rainforest-podcast/model_inventory.json').read_text())
for model in inventory['models']:
    if model['role'] != 'selected':
        continue
    archive = base / model['archive']['filename']
    with archive.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    assert actual == model['archive']['sha256'], f'Archive differs from recorded model: {archive}'
    print('Verified', archive.name)
PYCODE
tar xjf "$PODCAST_MODEL_DIR/vits-piper-en_US-ryan-high.tar.bz2" -C "$PODCAST_MODEL_DIR"
tar xjf "$PODCAST_MODEL_DIR/vits-piper-en_GB-cori-high.tar.bz2" -C "$PODCAST_MODEL_DIR"
```

Render auditions, exercise recovery and controls, generate or resume the episode, then assemble and master it. Completed turns are checked against their content, settings, and SHA256 before reuse. Each completed span is also saved through the repository's `SegmentCache`. Failed turns are retried up to three times.

```bash
.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase previews
.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase features
.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase generate --speed 0.67
.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase assemble
.venv/bin/python artifacts/amazon-rainforest-podcast/master_audio.py
```

The shorter command `.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase all --speed 0.67` performs the inference stages and native assembly. Mastering is a separate command so it can be repeated independently. The helpers write their outputs beside the scripts. The retained benchmarks describe the original evaluation run. New inference runs have their own measured times and hardware-dependent samples.

### Transcription checks

Download the local Whisper models and verify their archive hashes. The base-model archive was originally stored under the shorter local name `base.en.tar.bz2`. These commands use the official asset filename and compare its contents with the same recorded hash.

```bash
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-tiny.en.tar.bz2 -o "$PODCAST_MODEL_DIR/sherpa-onnx-whisper-tiny.en.tar.bz2"
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-base.en.tar.bz2 -o "$PODCAST_MODEL_DIR/sherpa-onnx-whisper-base.en.tar.bz2"
.venv/bin/python - <<'PYCODE'
import hashlib
import json
import os
from pathlib import Path

base = Path(os.environ['PODCAST_MODEL_DIR']).expanduser()
inventory = json.loads(Path('artifacts/amazon-rainforest-podcast/model_inventory.json').read_text())
models = [inventory['asr_model'], *inventory['additional_asr_models']]
for model in models:
    archive = base / model['download_url'].rsplit('/', 1)[1]
    with archive.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    assert actual == model['archive']['sha256'], f'ASR archive differs from recorded model: {archive}'
    print('Verified', archive.name)
PYCODE
tar xjf "$PODCAST_MODEL_DIR/sherpa-onnx-whisper-tiny.en.tar.bz2" -C "$PODCAST_MODEL_DIR"
tar xjf "$PODCAST_MODEL_DIR/sherpa-onnx-whisper-base.en.tar.bz2" -C "$PODCAST_MODEL_DIR"
.venv/bin/python artifacts/amazon-rainforest-podcast/transcribe_audio.py
.venv/bin/python artifacts/amazon-rainforest-podcast/transcribe_audio.py --model "$PODCAST_MODEL_DIR/sherpa-onnx-whisper-base.en" --model-name base.en --output artifacts/amazon-rainforest-podcast/asr_transcript.base_crosscheck.json
```

### Model comparison

Download the additional VCTK model to reproduce the comparison. Its speaker IDs 4 and 57 represent the two comparison roles. The comparison records its own speed, model hashes, duration, and generation time.

```bash
curl -fL --retry 2 https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-vctk.tar.bz2 -o "$PODCAST_MODEL_DIR/vits-vctk.tar.bz2"
.venv/bin/python - <<'PYCODE'
import hashlib
import json
import os
from pathlib import Path

base = Path(os.environ['PODCAST_MODEL_DIR']).expanduser()
inventory = json.loads(Path('artifacts/amazon-rainforest-podcast/model_inventory.json').read_text())
model = next(row for row in inventory['models'] if row['model_name'] == 'vits-vctk')
archive = base / model['archive']['filename']
with archive.open('rb') as stream:
    actual = hashlib.file_digest(stream, 'sha256').hexdigest()
assert actual == model['archive']['sha256'], 'VCTK archive differs from recorded model'
print('Verified', archive.name)
PYCODE
tar xjf "$PODCAST_MODEL_DIR/vits-vctk.tar.bz2" -C "$PODCAST_MODEL_DIR"
.venv/bin/python - <<'PYCODE'
import os
from pathlib import Path

models = Path(os.environ['PODCAST_MODEL_DIR']).expanduser()
source = models / 'vits-vctk'
selected = models / 'vctk-fp32'
selected.mkdir(exist_ok=True)
files = {'model.onnx': 'vits-vctk.onnx', 'tokens.txt': 'tokens.txt', 'lexicon.txt': 'lexicon.txt'}
for name, original in files.items():
    target = source / original
    assert target.is_file(), target
    link = selected / name
    if link.is_symlink() and link.resolve() == target.resolve():
        continue
    if link.exists() or link.is_symlink():
        raise RuntimeError(f'Existing comparison input requires inspection: {link}')
    link.symlink_to(target.resolve())
PYCODE
.venv/bin/python artifacts/amazon-rainforest-podcast/run_podcast.py --phase compare
```

## Evaluate the results

`benchmark_results.json` and `quality_report.md` contain measured generation performance and output checks. `transcription_results.json` records independently decoded speech, reference coverage, and word error rate. An ASR mismatch can come from pronunciation, spelling, tokenization, or recognition error. It requires inspection before being attributed to the TTS engine.

Rebuild the current-run report from its retained measurements with `.venv/bin/python artifacts/amazon-rainforest-podcast/finalize_report.py`. The retained full-generation and refinement measurements describe this evaluation run.

`transcript.srt` uses the authored script and measured turn boundaries. Cue boundaries within each turn are interpolated. `asr_transcript.*` files preserve independent recognition output. `chapters.json` records the actual mastered chapter positions.

The selected adapter supports preset identity and speaking speed. Separate real-inference checks exercise the repository's pause, slow, emphasis, pronunciation, stitching, and recovery paths. Neural laughter, sigh direction, whispered direction, emotion instructions, voice design, and seed control are unsupported by this adapter. The episode conveys tone through its wording, punctuation, and measured pacing.

During the recorded cloud evaluation, the network policy blocked Hugging Face and institutional science pages. Speech models and local ASR were obtained from official GitHub release assets. `sources.md` identifies the scientific reference targets and the remaining live-source verification limitation. The existing provenance hook is called for speech. Its AudioSeal model download received HTTP403 during that run, and the repository's normal failure handling passed through the original speech. Export metadata labels the speakers synthetic. The cloud environment draft records the requested domain additions. A separate checkout uses its own network configuration.

Subjective listening and professional-platform naturalness ranking require human evaluation. The measured results cover playable audio, signal quality, timing, transcription, and repository behavior.
