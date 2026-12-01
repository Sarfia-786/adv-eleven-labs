# Hindi conversations

Two original conversations between fictional speakers, generated locally with Supertonic 3 in Hindi. Open either MP3 on GitHub and choose **Download raw file** to play it on your device.

| Conversation | Voices | Duration | Files |
| --- | --- | ---: | --- |
| बारिश और चाय | F2 and M1 | 0:43 | [MP3](baarish-aur-chai.mp3) · [Transcript](baarish-aur-chai.md) |
| अमेज़न की पहेली | F4 and M4 | 0:36 | [MP3](amazon-ki-paheli.mp3) · [Transcript](amazon-ki-paheli.md) |

The chai dialogue also has a second recording with AI4Bharat’s Hindi model. [Compare both recordings](hindi-voice-comparison.md)

Each speaker has a consistent voice. Short lines are synthesized as individual turns, with quiet edges trimmed and speaker levels matched before mastering. The final files are mono 44.1 kHz MP3 at 192 kbps, around −19 LUFS. The accompanying JSON files record each take’s settings, source hash, timestamps and export measurements.

## Model and provenance

The model is Supertone’s Supertonic 3, using the Sherpa-ONNX INT8 export. The seven inference files match the SHA-256 hashes in VoiceStudio’s mobile model catalog. Hindi was selected for every turn. [Model catalog](../../mobile/contract/models.source.json) · [Official Sherpa archive](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models)

Both recordings are AI-generated. The model is subject to the upstream OpenRAIL-M terms. The repository’s model acceptance and provenance code ran during synthesis. The AudioSeal checkpoint download was blocked, so the provenance hook passed through the speech and the exported files identify it as synthetic in their metadata. [Model terms](https://huggingface.co/Supertone/supertonic-3/blob/main/LICENSE)

The Amazon exchange adapts the earlier episode’s discussion of seed dispersal by fish. [Amazon episode sources](https://github.com/Sarfia-786/adv-eleven-labs/blob/01620ca70bc5c79fbb33f10c1117a3c58c4e6b36/artifacts/amazon-rainforest-podcast/sources.md)

## Audio checks

The delivered MP3s decoded without clipped or nonfinite samples. Whisper large-v3-turbo processed all 16 turns of the final chai mix and returned 22 word errors against 129 script words. The same check recovered the key lines of the first Amazon mix. A repeat check on turns 9–11 of the delivered Amazon mix recovered the revised line about seeds leaving the fish’s stomach. These checks measure transcription agreement. Listening-based voice quality was unassessed.
