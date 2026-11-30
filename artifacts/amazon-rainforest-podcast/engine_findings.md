# Engine and licensing findings

The selected presets are Ryan high for Alex and Cori high for Maya. Both run through the repository's `SherpaOnnxBackend`, using full-precision ONNX models at their native 22,050 Hz. High identifies the published Piper model tier. Comparative listening quality and a ranking against commercial platforms require listening evaluation.

Ryan's archived model card identifies US English and the RyanSpeech dataset under CC BY-NC-SA 4.0. This episode is a noncommercial evaluation. Cori's archived card identifies a UK English female voice trained from public-domain LibriVox recordings. These are model-card declarations about the datasets. Complete voice rights, provenance, and general output ownership were not independently established. The fictional character names describe roles in this episode. The underlying preset credits remain RyanSpeech/Piper and Cori/Piper. [Ryan model card](https://github.com/rhasspy/piper-samples/blob/1a510ef8b0b1aa20fdc7f5db8753efcce65c0188/samples/en/en_US/ryan/high/MODEL_CARD) [Cori model card](https://github.com/rhasspy/piper-samples/blob/1a510ef8b0b1aa20fdc7f5db8753efcce65c0188/samples/en/en_GB/cori/high/MODEL_CARD)

The downloaded Jenny archive describes a model fine-tuned from Lessac medium. The current Piper sample repository describes a later Jenny model derived from Hi-Fi TTS. Both copies are retained under `model_cards/` so the newer card does not silently replace the evidence accompanying the downloaded weights. The source Jenny dataset describes an Irish female voice and permits commercial use with interface attribution as Jenny, preferably Jenny (Dioco). The Lessac-base terms remain unresolved for this archived comparison candidate. [Jenny dataset terms](https://github.com/dioco-group/jenny-tts-dataset)

The VCTK archive has 109 preset speaker IDs and no included model card or standalone weight licence. VITS code carries the MIT licence. This code licence establishes no complete rights chain for the converted weights and source voices. Speaker IDs in the VITS training files are shuffled. Numeric order does not establish accent, gender, or original speaker identity. [VITS project](https://github.com/jaywalnut310/vits)

The repository's per-model acceptance function is retained. Its documented behavior treats a local model-directory identity as external to the registry. Model and dataset terms therefore require separate inspection for these user-supplied directories. The generation helper calls `ensure_engine_accepted` and routes generated tensors through `mark_synthetic`. The marking function follows existing preferences and installation state. Calling it establishes pipeline coverage without establishing that an invisible watermark was embedded.

## Supported controls

The desktop Sherpa adapter forwards speed and numeric speaker ID. It exposes neither voice design nor emotion directions, whispering, laughter, sighs, or reproducible generation seeds. Sending unsupported reaction tags directly to the model risks spoken tags. The shared audiobook parser and renderer handle voice switches, pauses, slow/fast/emphasis spans, pronunciation overrides, stitching, and segment caching. Measured behavior belongs in the run's feature and quality reports.

## Repository mismatch found

The Sherpa engine guide advertises multiple families including Kokoro. Its current desktop loader constructs `OfflineTtsVitsModelConfig` exclusively. A Kokoro checkpoint needs the corresponding Kokoro configuration and voice data. The advertised desktop Kokoro path therefore lacks implementation in this loader. This evaluation preserves application code and uses the implemented VITS path.

## Artifact identity and parameter counts

The `tts-models` and `asr-models` release tags identify download locations that can change. At inspection, both tags resolved to Git commit `38ad05bdf8163e31275288d4e9945508d34cbf25`. This commit alone does not identify mutable release assets. `model_inventory.json` records exact model and archive sizes and SHA256 hashes. Those hashes identify the downloaded bytes. They provide no independent upstream signature verification.

ONNX initializer elements were counted directly using ONNX 1.23.2. Ryan contains 28,290,806 serialized initializer elements, Cori 28,314,907, Jenny 15,650,556, and VCTK 30,087,771. These include fixed tensors and constants in an exported inference graph. Exact original training parameter counts remain unverified.

Piper archives also bundle eSpeak NG phonemizer assets, whose GPL-3.0 terms apply to their redistribution. The runtime's Apache-2.0 code, phonemizer terms, and model/dataset terms each retain their own scope. Copies of retrieved licensing evidence are included under `model_cards/`.

## Reproduce the model comparison

Use the portable runtime configuration, verified model downloads, and comparison commands in the output README. `PODCAST_MODEL_DIR` selects the model location, and `PODCAST_DATA_DIR` selects writable application data. Both helpers default to a cache directory under the user's home when these variables are omitted. [Reproduction instructions](README.md#reproduce)

The comparison uses the selected Ryan and Cori presets and the VCTK full-precision model through the same repository engine. VCTK speaker IDs 4 and 57 represent the two comparison roles. The helper records actual settings, model hashes, generation time, and duration. These VCTK speaker identities were candidate presets whose gender and accent were not independently verified in this audit.

The documented `vctk-fp32` directory exposes one full-precision model through symlinks to the downloaded VCTK model and text assets. The original archive includes both float and int8 graphs, and the repository loader requires an unambiguous ONNX selection. The comparison uses the original full-precision graph bytes.
