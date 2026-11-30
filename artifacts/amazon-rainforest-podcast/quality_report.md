# Podcast evaluation report

**Inside the Amazon: The Living Heart of Earth** contains 2,638 authored spoken words in 101 dialogue turns. All speech was inferred locally through VoiceStudio's Sherpa adapter and audiobook core. The two final editions meet the requested duration and signal targets.

| Measurement | Observed result |
| --- | --- |
| Models and revisions | Piper Ryan high and Cori high float32 ONNX. Official Sherpa `tts-models` release assets identified by exact SHA256 in `model_inventory.json`. The release tag is mutable. |
| Selection rationale | Full-precision high-tier Piper presets matched the requested speaker roles and were available from official GitHub assets. Hugging Face weight retrieval was blocked, limiting other engine trials. Desktop Kokoro loading also requires an adapter correction. No perceptual ranking of all repository engines was established. |
| Parameter count | Exact training counts unverified. Exported initializer elements measured at 28,290,806 for Ryan and 28,314,907 for Cori, including fixed buffers and constants. |
| Licensing evidence | Ryan model card declares RyanSpeech CC BY-NC-SA 4.0. Cori card declares public-domain LibriVox source recordings. This is a noncommercial evaluation. Archived cards preserve the available terms. |
| Hardware | Five allocated AMD EPYC 9V74 vCPUs, 33.29 GiB RAM, Linux, no exposed GPU. |
| CPU and GPU usage | Episode inference averaged 99.52% process CPU, approximately 1.00 core out of five. GPU unused. |
| Peak inference RAM and VRAM | Sampled process RSS 1.203 GiB. VRAM not applicable. |
| Mastering RAM | Sampled summed process-tree RSS 2.333 GiB. Shared pages can be counted repeatedly. |
| Final audio duration | 1200.002 seconds, approximately 20.000 minutes. |
| Native raw duration and pacing | 1240.804 seconds. Mastered tempo ratio 1.034003, preserving pitch, with no silence padding. |
| Episode generation time | 853.640 seconds including initial generation and two-turn refinement. Downloads, auditions, calibration, ASR and mastering excluded. |
| Mastering time | 355.077 seconds including FFmpeg and signal checks. |
| Real-time factor | 0.6880 against native audio, 0.7114 against final audio. |
| Segment results | 101 successful final turns, zero failed final turns, 0 inference retries. Two turns deliberately refined. |
| Sample rate and format | Native mono float32 WAV at 22,050 Hz. Stereo PCM24 WAV and 192 kbit/s MP3 delivery at 48,000 Hz. Resampling adds no source fidelity. |
| Transcription accuracy | Whisper base.en WER 3.4822% (92/2642 normalized words), tiny.en WER 4.9584% (131/2642). Both cover all 101 final segments. |
| Speaker distinction | Separate fixed models throughout. Preview median pitch estimates were approximately 143 Hz for Alex and 200 Hz for Maya. Perceptual identity consistency remains unevaluated. |
| Cache recovery | Deliberate interruption exercised, 1 span reused on recovery, 4 cache hits on repeat. Maximum repeat difference 0.00003052, approximately one PCM16 quantization step. |
| Source verification | Reliable institutional and publication references are listed in `sources.md`. Current online full text was inaccessible through the proxy. |

| Output | Duration, s | Size, MiB | LUFS-I | True peak, dBTP | Decode |
| --- | --- | --- | --- | --- | --- |
| amazon_rainforest_clean.wav | 1200.002 | 329.59 | -16.00 | -1.20 | Passed |
| amazon_rainforest_clean.mp3 | 1200.002 | 27.47 | -16.27 | -1.44 | Passed |
| amazon_rainforest_cinematic.wav | 1200.002 | 329.59 | -16.00 | -1.20 | Passed |
| amazon_rainforest_cinematic.mp3 | 1200.002 | 27.47 | -16.27 | -1.44 | Passed |

All four files decoded successfully with zero nonfinite or full-scale samples. The quiet-run measurements are recorded per file in `benchmark_results.json`.

| Feature outcome | Evidence |
| --- | --- |
| Passed | Real local float32 TTS through the repository adapter. 101 ordered two-voice longform segments and native assembly. Fixed male US and female UK preset identity mapping. Several auditions and same-text model comparison. Repository dialogue parser and pause, speed, rate-based emphasis controls. Supported pronunciation override after revised respelling. Intentional short-sample interruption followed by cached recovery. 99 unchanged turns reused during final two-turn refinement. Stereo loudness-balanced WAV and MP3 exports. 20-minute duration, playable decode, no full-scale or nonfinite samples. Independent full-episode local ASR with two models. |
| Failed and corrected | Initial pronunciation respelling produced 50% ASR disagreement on a six-word sample. A revised respelling with context recovered all words under tiny.en and base.en. Original samples and results remain available. Turn 91 was simplified after an ambiguous short phrase and then recovered with zero WER. |
| Blocked | Invisible AudioSeal embedding and live scientific-source retrieval received HTTP403 from network policy. |
| Unsupported | Voice design, Neural laughter and sigh direction, Whisper direction, Written emotion instructions, Generation seed control. |
| Untested or uncertain | Subjective listening, accent authenticity, long-term perceived identity, emotional acting, and professional-platform naturalness ranking were not evaluated. ASR word disagreement combines recognition and synthesis effects. It is not a perceptual quality score. Subtitle timing inside each measured turn is interpolated. Word alignment was not performed. HTTP batch-queue endpoints, GPU acceleration, and other operating systems were not exercised. |

The 64-word model comparison uses the same text in both configurations. At native speed 0.65, Piper produced about 28.1 seconds and VCTK about 28.3 seconds. Base.en WER was 1.5625% for Piper and 10.9375% for VCTK. These are two model configurations of the same repository engine. This comparison measures recognizer agreement and runtime behavior.

The selected models give Alex a US male preset and Maya a UK female preset. Neural conversational reactions and performance direction remain outside this adapter's capabilities. No human listening score or professional-platform comparison was measured.

| Finding | Improvement supported by this evaluation |
| --- | --- |
| Sherpa documentation advertises Kokoro, while the desktop adapter constructs VITS configuration exclusively. | Add model-family-aware configuration in a separate code change and validate real Kokoro inference. |
| Repository span caching writes PCM16 and introduces a small quantization difference on reuse. | Offer float-preserving cache storage for original-quality evaluation. |
| AudioSeal retrieval failed under the current policy. | Permit the required destination and preload verified assets before repeating provenance checks. |
| Pronunciation quality depended on the respelling. | Preview individual overrides with context and retain failed trials for comparison. |
| Perceptual naturalness remains unmeasured. | Conduct blinded human listening of raw samples and the clean episode before ranking voice quality. |

The raw conversation and segment files preserve native sample rate. The cinematic bed contains original filtered noise, synthetic birdlike chirps, and synthesized music. It uses no field recordings or third-party music. Subtitle cues interpolate within measured turns. Chapter positions follow the mastered timeline.

Exact generation, recovery, mastering, and ASR commands are in `README.md`. Model hashes and cards are in `model_inventory.json` and `model_cards/`. No tracked application files were changed or committed.
