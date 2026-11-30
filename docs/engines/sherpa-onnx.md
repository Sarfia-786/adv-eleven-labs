# VoiceStudio — Sherpa-ONNX Engine

Sherpa-ONNX (k2-fsa/sherpa-onnx) is a unified C++ ONNX runtime that wraps
20+ TTS model families (VITS, MeloTTS, Piper, Kokoro, Matcha, and more)
behind one API, with pre-built wheels for Linux, Windows, and macOS (x86 and
ARM). You bring the model: point VoiceStudio at any downloaded sherpa-onnx
TTS model directory.

VoiceStudio's adapter loads VITS/Piper models and Kokoro v1.0 ONNX archives.

## When to pick it

- You want a specific community model (e.g. a Piper or VITS voice for your
  language) that no other engine hosts.
- You need a dependable CPU engine with optional CUDA acceleration.

## Setup

1. Install the runtime:

   ```bash
   pip install sherpa-onnx
   ```

2. Download a TTS model from the
   [sherpa-onnx releases](https://github.com/k2-fsa/sherpa-onnx/releases)
   and unpack it somewhere permanent.

3. Point VoiceStudio at the model directory and restart:

   ```bash
   export OMNIVOICE_SHERPA_MODEL=/path/to/model-dir
   ```

4. Select the engine via **Model Catalogue** (TTS tab → **Use**) or
   `OMNIVOICE_TTS_BACKEND=sherpa-onnx`.

The selected directory must contain `tokens.txt` and one model: either
`model.onnx`, or the voice-named `.onnx` file found in a Piper archive. When
present, `espeak-ng-data/` is used for Piper phonemization and `lexicon.txt` is
used by lexicon-driven VITS models such as MeloTTS and Chinese voices; neither
requires another setting.

Sherpa-ONNX has no bundled default model, so the engine reports unavailable — with the
reason — until `OMNIVOICE_SHERPA_MODEL` points at a valid directory. (Before
this gate, selecting the engine unconfigured produced a failure mislabeled
as out-of-memory —
[#919](https://github.com/debpalash/VoiceStudio/issues/919).)

## Configuration

| Variable | Default | Meaning |
| --- | --- | --- |
| `OMNIVOICE_SHERPA_MODEL` | unset | Path to the unpacked directory containing `tokens.txt` and either `model.onnx` or one voice-named `.onnx` file. |

### Example: a US English Piper voice

```bash
curl -LO https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-en_US-lessac-medium.tar.bz2
tar xjf vits-piper-en_US-lessac-medium.tar.bz2
export OMNIVOICE_SHERPA_MODEL="$PWD/vits-piper-en_US-lessac-medium"
```

Any other Piper voice is set up identically; just swap in its archive name and
the folder it unpacks to.

### Hindi voices with Kokoro

The adapter also loads Kokoro v1.0 archives containing `voices.bin`. Kokoro's
82M-parameter model is published on Hugging Face as `hexgrad/Kokoro-82M`.
The official Sherpa distribution provides its ONNX export for local CPU inference.

```bash
curl -fLO https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2
tar xjf kokoro-multi-lang-v1_0.tar.bz2
export OMNIVOICE_SHERPA_MODEL="$PWD/kokoro-multi-lang-v1_0"
export OMNIVOICE_TTS_BACKEND=sherpa-onnx
```

Keep the archive's folder name to expose its known Hindi presets in the existing
preset selector. Select **Hindi** and choose `hf_alpha` or `hf_beta` for a female
voice, or `hm_omega` or `hm_psi` for a male voice. Their numeric speaker IDs are
31, 32, 33, and 34 respectively. Custom or renamed exports can use numeric IDs.
The model needs `model.onnx`, `voices.bin`, `tokens.txt`, and `espeak-ng-data/`.

The same presets work through the existing local speech API.

```json
{"model":"sherpa-onnx","voice":"hf_alpha","language":"Hindi","input":"नमस्कार! आपका स्वागत है।","response_format":"wav"}
```

Send the request to `POST /v1/audio/speech` using the API's configured
authentication. The request's language reaches Kokoro's phonemizer on every
call. Auto derives Hindi from a selected Hindi preset. With no selected voice,
an explicit Hindi request uses `hf_alpha` for this archive.

Kokoro uses native 24 kHz output. Its eSpeak frontend exposes English, Spanish,
French, Hindi, Italian, and Brazilian Portuguese. Kokoro's weights are Apache-2.0
licensed. The archive also includes separate eSpeak licence terms. Review the
included files before redistribution. [Upstream model](https://huggingface.co/hexgrad/Kokoro-82M)

Hindi is also available through the existing Piper path with the official
`vits-piper-hi_IN-pratham-medium` and `vits-piper-hi_IN-priyamvada-medium`
archives. Their model cards declare CC BY-NC-SA 4.0 dataset terms and native
22.05 kHz output.

## Licences

Models supplied through this directory remain subject to their own licence
terms. Because VoiceStudio does not provide or catalogue this model, its
catalogue licence prompt does not cover it. Read the model card included in
the unpacked folder before using or distributing generated audio.

## Behaviour notes

- Output defaults to 22.05 kHz (the VITS default); once a model is loaded,
  its own sample rate is used.
- CPU is the universal baseline; the CUDA onnxruntime provider is available
  on Linux/Windows installs.
- **No cloning**: voices come from the model itself. Multi-speaker VITS and
  Kokoro models select a voice by numeric speaker id; speed is supported.
- Languages depend entirely on the model you download.

## Known limits

- One model at a time — switching models means changing
  `OMNIVOICE_SHERPA_MODEL` and restarting.
- No voice design, no reference-audio cloning, no emotion controls
  (see [expressive-speech.md](../expressive-speech.md)).

## Troubleshooting

- "OMNIVOICE_SHERPA_MODEL not set" / "No model.onnx in …": follow Setup
  above — the variable must point at the *unpacked* model directory, not
  the downloaded archive. A folder with multiple `.onnx` files and no exact
  `model.onnx` is also rejected because the intended voice is unclear.
- Number reading depends on whether the model language has a supported text
  normalizer. Comma decimals such as `2,5` reach the voice as digits; write
  them as words (for example, “two point five”) for more reliable speech.
- Other issues: [install/troubleshooting.md](../install/troubleshooting.md).

See also: [benchmarks.md](../benchmarks.md),
[languages.md](../languages.md),
[disk usage](disk-usage.md).
