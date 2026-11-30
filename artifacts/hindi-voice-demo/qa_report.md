# Hindi voice integration and sample checks

Kokoro v1.0 Hindi support is integrated into the existing Sherpa-ONNX adapter. The existing Piper path also generated Hindi successfully. Four complete voice samples were generated locally from the same 117-word Hindi reference. The model weights remain outside the repository.

| Check | Result |
| --- | --- |
| Runtime | Linux CPU inference. Application Sherpa-ONNX 1.13.6. |
| New model | Hugging Face hexgrad/Kokoro-82M, official full-precision Sherpa ONNX export. Model weights licensed Apache-2.0. |
| Hindi selector | hf_alpha, hf_beta, hm_omega and hm_psi exposed for the known v1.0 archive. |
| Language handling | Hindi, hi, hi-IN and Auto with a selected Hindi preset tested. Requests retain their own language without reloading the model. |
| Existing model compatibility | VITS/Piper loading and speaker/speed arguments covered by regression tests. |
| Targeted tests | 128 passed, 8 skipped. Includes 31 new Sherpa cases, existing engine tests, MLX preset tests and voice-design/seed contracts. |
| Real speech API | POST /v1/audio/speech returned HTTP 200 and an 8.669-second, 24 kHz WAV with hf_alpha and Hindi. |
| Exports | All eight WAV/MP3 exports decoded successfully, with zero nonfinite or full-scale samples and true peaks below -1 dBTP. |
| Playback levels | Mono WAVs measured approximately -19 LUFS. MP3s measured approximately -19.3 LUFS. |
| Preset quality | Subjective listening, naturalness and accent authenticity were unassessed. |

| Raw sample | Seconds | Native rate | Inference seconds |
| --- | --- | --- | --- |
| kokoro_female | 45.251 | 24000 Hz | 39.284 |
| kokoro_male | 45.565 | 24000 Hz | 38.846 |
| piper_female | 44.929 | 22050 Hz | 5.128 |
| piper_male | 36.109 | 22050 Hz | 4.067 |

The Kokoro female and male samples use hf_alpha and hm_omega. Piper uses Priyamvada and Pratham. Piper model cards declare CC BY-NC-SA 4.0 dataset terms, and these comparison files are for noncommercial evaluation. The bundled eSpeak component carries its own GPL licence terms. Model cards and exact archive/graph hashes are retained in model_inventory.json and model_cards/.

| Automated Hindi transcription | WER | Result |
| --- | --- | --- |
| kokoro_female.wav | 41.53% | Full-audio coverage with multilingual Whisper small |
| kokoro_male.wav | 32.20% | Full-audio coverage with multilingual Whisper small |
| piper_female.wav | 41.53% | Full-audio coverage with multilingual Whisper small |
| piper_male.wav | Unassessed | Repeated ASR token-budget limits. Attempts are retained as diagnostics. |

The ASR results contain substantial spelling and phonetic disagreements. They measure recognizer agreement with the reference. They do not establish a subjective quality score. Hindi recognition required an isolated Sherpa-ONNX 2.0.3 runtime to avoid the application-pinned runtime's partial-UTF-8 BPE normalization issue. The application dependency lockfiles were preserved. The report explicitly records partial ASR coverage.

The existing synthetic-audio provenance hook ran during speech generation. AudioSeal checkpoint retrieval returned HTTP 403, and its normal failure handling passed through speech. Invisible watermark embedding was unavailable. Synthetic-audio metadata is present in the mastered exports.

The normal CLI, model downloads, exact checksums and isolated ASR commands are documented in README.md. Native float WAVs remain available beside the mastered delivery files. All audio is distributed through Git LFS.
