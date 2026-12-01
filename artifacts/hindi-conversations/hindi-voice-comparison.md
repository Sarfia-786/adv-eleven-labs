# बारिश और चाय · Hindi voice comparison

The two AI-generated versions use the same 16 scripted turns, in the same order. Open an MP3 on GitHub and choose **Download raw file**.

| Version | Duration | Loudness | Hindi transcript word errors | Listen |
| --- | ---: | ---: | ---: | --- |
| Supertonic 3 · F2 and M1 | 42.8s | -19.35 LUFS | 22/129 (17.1%) | [MP3](baarish-aur-chai.mp3) |
| AI4Bharat Indic-TTS · female and male | 53.0s | -19.26 LUFS | 15/129 (11.6%) | [MP3](baarish-aur-chai-indic-tts.mp3) |

Both MP3s decoded without clipped or nonfinite samples. I used Whisper large-v3-turbo in Hindi on the same four groups of turns. Word errors measure agreement with the script. Naturalness by ear was unassessed.

The Indic-TTS sample uses the official Hindi FastPitch and HiFi-GAN checkpoints at 22.05 kHz. The export is mono 44.1 kHz MP3 at 192 kbps. The model metadata lists the MIT license. The repository’s provenance hook ran and the AudioSeal checkpoint was unavailable in this environment. The MP3 identifies the speech as synthetic in its metadata. [Checkpoints](https://github.com/AI4Bharat/Indic-TTS/releases/tag/v1-checkpoints-release) · [Model metadata](https://github.com/AI4Bharat/Indic-TTS/blob/ad2461c22c373f89a140c5d9fb617b101219bdad/inference/triton_server/ulca_models/indo-aryan.json)

OmniVoice and VoxCPM2 are also available in VoiceStudio. The official examples use different scripts. [OmniVoice Hindi](https://github.com/zhu-han/zhu-han.github.io/blob/97862043bedafb9dd6bd0344e2e017716793a20e/omnivoice/audios/minimax/generated/hindi_00041.wav) · [VoxCPM2 Hindi](https://github.com/OpenBMB/voxcpm2-demopage/blob/59b843d1830ec0f9fa44270d89e9dda95c641389/audio/language/hi_in.mp3)

SHA-256 of the Indic-TTS MP3

`56b3267eb97879fc1a8646140dd5234098133cee0ee9f2446e81cefefe4d1587`
