"""Regression coverage for the repository's multilingual Kokoro adapter.

The recording runtime verifies the public configuration and generation calls.
Actual model inference is exercised separately by the Hindi audio evaluation.
"""

from types import ModuleType, SimpleNamespace
import sys

import pytest
import torch

from services.tts_backend import SherpaOnnxBackend, TTSInputError, preset_voices_of


@pytest.fixture
def recording_sherpa(monkeypatch):
    recorder = SimpleNamespace(configs=[], calls=[])
    module = ModuleType("sherpa_onnx")
    module.OfflineTtsVitsModelConfig = lambda **kwargs: SimpleNamespace(**kwargs)
    module.OfflineTtsKokoroModelConfig = lambda **kwargs: SimpleNamespace(**kwargs)
    module.OfflineTtsModelConfig = lambda **kwargs: SimpleNamespace(**kwargs)
    module.OfflineTtsConfig = lambda **kwargs: SimpleNamespace(**kwargs)
    module.GenerationConfig = SimpleNamespace

    class RecordingTts:
        def __init__(self, config):
            recorder.configs.append(config)
            self.sample_rate = 24000 if hasattr(config.model, "kokoro") else 22050

        def generate(self, text, config=None, *, sid=0, speed=1.0):
            if config is None:
                recorder.calls.append({"text": text, "sid": sid, "speed": speed})
            else:
                recorder.calls.append({
                    "text": text,
                    "sid": config.sid,
                    "speed": config.speed,
                    "extra": dict(config.extra),
                })
            return SimpleNamespace(samples=[0.25, -0.5, 0.125])

    module.OfflineTts = RecordingTts
    monkeypatch.setitem(sys.modules, "sherpa_onnx", module)
    return recorder


@pytest.fixture
def kokoro_directory(monkeypatch, tmp_path):
    for filename in ("model.onnx", "tokens.txt", "voices.bin"):
        (tmp_path / filename).write_bytes(b"configuration-test")
    (tmp_path / "espeak-ng-data").mkdir()
    monkeypatch.setenv("OMNIVOICE_SHERPA_MODEL", str(tmp_path))
    return tmp_path


@pytest.fixture
def known_kokoro_directory(monkeypatch, tmp_path):
    directory = tmp_path / "kokoro-multi-lang-v1_0"
    directory.mkdir()
    for filename in ("model.onnx", "tokens.txt", "voices.bin"):
        (directory / filename).write_bytes(b"configuration-test")
    (directory / "espeak-ng-data").mkdir()
    monkeypatch.setenv("OMNIVOICE_SHERPA_MODEL", str(directory))
    return directory


def test_kokoro_loads_its_model_family_configuration(recording_sherpa, kokoro_directory):
    backend = SherpaOnnxBackend()
    assert backend.supported_languages == ["en", "es", "fr", "hi", "it", "pt"]

    backend._ensure_loaded()

    assert len(recording_sherpa.configs) == 1
    model_config = recording_sherpa.configs[0].model
    assert not hasattr(model_config, "vits")
    kokoro = model_config.kokoro
    assert kokoro.model == str(kokoro_directory / "model.onnx")
    assert kokoro.voices == str(kokoro_directory / "voices.bin")
    assert kokoro.tokens == str(kokoro_directory / "tokens.txt")
    assert kokoro.data_dir == str(kokoro_directory / "espeak-ng-data")
    assert kokoro.lang == "en-us"
    assert backend.sample_rate == 24000


def test_kokoro_switches_request_language_without_reloading(recording_sherpa, kokoro_directory):
    backend = SherpaOnnxBackend()

    hindi = backend.generate("नमस्ते", language="Hindi", speaker_id=33, speed=0.9)
    english = backend.generate("Hello", language="en-GB", speaker_id=33, speed=1.1)

    assert len(recording_sherpa.configs) == 1
    assert recording_sherpa.calls == [
        {"text": "नमस्ते", "sid": 33, "speed": 0.9, "extra": {"lang": "hi"}},
        {"text": "Hello", "sid": 33, "speed": 1.1, "extra": {"lang": "en-gb"}},
    ]
    assert hindi.dtype == torch.float32
    assert hindi.shape == english.shape == (1, 3)
    torch.testing.assert_close(hindi, torch.tensor([[0.25, -0.5, 0.125]]))


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("Hindi", "hi"),
        ("hi", "hi"),
        ("hi-IN", "hi"),
        (None, "en-us"),
        ("Auto", "en-us"),
        ("en-GB", "en-gb"),
        ("British English", "en-gb"),
        ("pt", "pt-br"),
    ],
)
def test_kokoro_normalizes_language_for_each_generation(
    recording_sherpa, kokoro_directory, requested, expected
):
    backend = SherpaOnnxBackend()

    backend.generate("A short sample", language=requested, speaker_id=31, speed=0.85)

    assert recording_sherpa.calls == [{
        "text": "A short sample", "sid": 31, "speed": 0.85,
        "extra": {"lang": expected},
    }]


def test_kokoro_rejects_unsupported_language_before_synthesis(recording_sherpa, kokoro_directory):
    backend = SherpaOnnxBackend()

    with pytest.raises(ValueError, match="doesn't support language"):
        backend.generate("Unsupported language", language="Japanese")

    assert recording_sherpa.calls == []


def test_vits_retains_legacy_speaker_and_speed_call(recording_sherpa, monkeypatch, tmp_path):
    (tmp_path / "voice.onnx").write_bytes(b"configuration-test")
    (tmp_path / "tokens.txt").write_text("tokens", encoding="utf-8")
    monkeypatch.setenv("OMNIVOICE_SHERPA_MODEL", str(tmp_path))
    backend = SherpaOnnxBackend()

    audio = backend.generate("Legacy VITS request", speaker_id=7, speed=1.2)

    assert backend.supported_languages == ["multi"]
    assert backend.sample_rate == 22050
    assert hasattr(recording_sherpa.configs[0].model, "vits")
    assert not hasattr(recording_sherpa.configs[0].model, "kokoro")
    assert recording_sherpa.calls == [{"text": "Legacy VITS request", "sid": 7, "speed": 1.2}]
    assert audio.shape == (1, 3)


def test_known_kokoro_exposes_hindi_presets_without_loading_weights(
    recording_sherpa, known_kokoro_directory
):
    assert preset_voices_of(SherpaOnnxBackend) == ["hf_alpha", "hf_beta", "hm_omega", "hm_psi"]
    assert recording_sherpa.configs == []


def test_unknown_kokoro_directory_hides_version_specific_presets(
    recording_sherpa, kokoro_directory
):
    assert preset_voices_of(SherpaOnnxBackend) == []
    assert recording_sherpa.configs == []


def test_piper_directory_hides_kokoro_presets(recording_sherpa, kokoro_directory):
    (kokoro_directory / "voices.bin").unlink()

    assert preset_voices_of(SherpaOnnxBackend) == []
    assert recording_sherpa.configs == []


@pytest.mark.parametrize(
    ("voice", "expected_sid"),
    [("hf_alpha", 31), ("hf_beta", 32), ("hm_omega", 33), ("hm_psi", 34), ("33", 33)],
)
def test_known_kokoro_resolves_named_and_numeric_voice_requests(
    recording_sherpa, known_kokoro_directory, voice, expected_sid
):
    backend = SherpaOnnxBackend()

    backend.generate("A voice selection sample", language="Hindi", voice=voice, speed=0.95)

    assert recording_sherpa.calls == [{
        "text": "A voice selection sample", "sid": expected_sid,
        "speed": 0.95, "extra": {"lang": "hi"},
    }]


def test_known_kokoro_defaults_to_hindi_voice_for_hindi_requests(
    recording_sherpa, known_kokoro_directory
):
    backend = SherpaOnnxBackend()

    backend.generate("A Hindi default voice sample", language="Hindi")

    assert recording_sherpa.calls == [{
        "text": "A Hindi default voice sample", "sid": 31,
        "speed": 1.0, "extra": {"lang": "hi"},
    }]


def test_known_kokoro_preserves_explicit_speaker_zero(
    recording_sherpa, known_kokoro_directory
):
    backend = SherpaOnnxBackend()

    backend.generate("An explicit numeric speaker sample", language="Hindi", speaker_id=0)

    assert recording_sherpa.calls[0]["sid"] == 0


def test_known_kokoro_rejects_unknown_named_voice(recording_sherpa, known_kokoro_directory):
    backend = SherpaOnnxBackend()

    with pytest.raises(TTSInputError):
        backend.generate("A voice selection sample", language="Hindi", voice="hf_missing")

    assert recording_sherpa.calls == []


@pytest.mark.parametrize("language", [None, "Auto"])
@pytest.mark.parametrize("selection", [{"voice": "hf_alpha"}, {"voice": "33"}, {"speaker_id": 34}])
def test_known_hindi_voice_supplies_auto_language(
    recording_sherpa, known_kokoro_directory, language, selection
):
    backend = SherpaOnnxBackend()

    backend.generate("A language routing sample", language=language, **selection)

    assert recording_sherpa.calls[0]["extra"] == {"lang": "hi"}


@pytest.mark.parametrize(("language", "expected"), [("English", "en-us"), ("en-GB", "en-gb")])
def test_explicit_english_language_wins_over_hindi_voice_preset(
    recording_sherpa, known_kokoro_directory, language, expected
):
    backend = SherpaOnnxBackend()

    backend.generate("An English language sample", language=language, voice="hf_alpha")

    assert recording_sherpa.calls == [{
        "text": "An English language sample", "sid": 31,
        "speed": 1.0, "extra": {"lang": expected},
    }]
