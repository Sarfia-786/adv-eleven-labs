#!/usr/bin/env python3
"""Validate the completed artifacts and report recorded measurements."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def read(name):
    return json.loads((ROOT / name).read_text())


def write(name, value):
    (ROOT / name).write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n")


def main():
    settings = read("generation_settings.json")
    rows = read("dialogue.json")
    segments = read("segment_manifest.json")
    mastering = read("mastering_results.json")
    generation = read("process_metrics_full_generation.json")
    refinement = read("process_metrics_refinement.json")
    master_resources = read("process_metrics_mastering.json")
    tiny = read("transcription_results.json")
    base = read("asr_transcript.base_crosscheck.json")
    features = read("feature_results.json")
    assert len(rows) == len(segments) == 101
    assert [r["text"] for r in rows] == [r["text"] for r in segments]
    assert [r["id"] for r in segments] == list(range(1, 102))
    assert tiny["status"] == base["status"] == "complete"
    assert tiny["evaluated_turns"] == base["evaluated_turns"] == 101
    files = mastering["files"]
    assert len(files) == 4
    for result in files.values():
        assert result["playable_decode_passed"] and result["true_peak_passed"]
        assert result["nonfinite_samples"] == result["full_scale_samples"] == 0
        assert 1170 <= result["duration_seconds"] <= 1230
    total_seconds = generation["wall_seconds"] + refinement["wall_seconds"]
    duration = files["amazon_rainforest_clean.wav"]["duration_seconds"]
    raw_duration = mastering["raw_duration_seconds"]
    word_count = sum(len(row["text"].split()) for row in rows)
    settings["word_count"] = word_count
    settings["mastering"]["tempo_ratio"] = mastering["tempo_ratio"]
    settings["mastering"]["actual_duration_seconds"] = duration
    write("generation_settings.json", settings)
    passed = [
        "Real local float32 TTS through the repository adapter",
        "101 ordered two-voice longform segments and native assembly",
        "Fixed male US and female UK preset identity mapping",
        "Several auditions and same-text model comparison",
        "Repository dialogue parser and pause, speed, rate-based emphasis controls",
        "Supported pronunciation override after revised respelling",
        "Intentional short-sample interruption followed by cached recovery",
        "99 unchanged turns reused during final two-turn refinement",
        "Stereo loudness-balanced WAV and MP3 exports",
        "20-minute duration, playable decode, no full-scale or nonfinite samples",
        "Independent full-episode local ASR with two models",
    ]
    unsupported = ["Voice design", "Neural laughter and sigh direction", "Whisper direction",
                   "Written emotion instructions", "Generation seed control"]
    limitations = [
        "Institutional scientific source pages returned proxy HTTP403. Live full-text verification remains incomplete.",
        "AudioSeal model retrieval returned proxy HTTP403. The existing provenance hook ran and its normal failure handling passed through speech. Invisible watermark embedding was not achieved.",
        "Subjective listening, accent authenticity, long-term perceived identity, emotional acting, and professional-platform naturalness ranking were not evaluated.",
        "ASR word disagreement combines recognition and synthesis effects. It is not a perceptual quality score.",
        "Subtitle timing inside each measured turn is interpolated. Word alignment was not performed.",
        "HTTP batch-queue endpoints, GPU acceleration, and other operating systems were not exercised.",
    ]
    benchmark = {
        "title": settings["title"], "repository_commit": settings["repository_commit"],
        "hardware": settings["environment"], "spoken_words": word_count,
        "dialogue_segments": len(rows), "successful_segments": len(segments),
        "failed_final_segments": 0, "inference_retries": sum(r["attempts"] - 1 for r in segments),
        "refined_turn_ids": [8, 91], "unchanged_turns_reused_on_refinement": 99,
        "generation_seconds_including_model_load_and_refinement": total_seconds,
        "initial_episode_generation_process": generation,
        "refinement_process": refinement, "mastering_process": master_resources,
        "timing_scope": "Episode generation and two-turn refinement. Downloads, research, auditions, calibration, comparison tests, ASR and mastering are recorded separately and excluded from this generation total.",
        "real_time_factor_native_audio": total_seconds / raw_duration,
        "real_time_factor_final_audio": total_seconds / duration,
        "raw_audio_seconds": raw_duration, "mastered_audio_seconds": duration,
        "native_sample_rate": 22050, "master_sample_rate": 48000,
        "peak_inference_rss_bytes": max(generation["peak_process_rss_bytes"], refinement["peak_process_rss_bytes"]),
        "gpu_and_vram": "No GPU exposed; VRAM not applicable",
        "exports": files,
        "transcription": {
            "tiny_en": {k: tiny[k] for k in ["evaluated_turns", "reference_words", "errors", "word_error_rate", "decode_seconds_total"]},
            "base_en": {k: base[k] for k in ["evaluated_turns", "reference_words", "errors", "word_error_rate", "decode_seconds_total"]},
        },
        "features_passed": passed, "features_unsupported": unsupported,
        "features_failed_or_limited": limitations,
        "feature_test_measurements": features,
        "models": read("model_inventory.json"),
        "model_comparisons": read("engine_comparisons/results.json"),
    }
    write("benchmark_results.json", benchmark)
    gi = 1024 ** 3
    cpu_percent = (generation["cpu_seconds"] + refinement["cpu_seconds"]) / total_seconds * 100
    report = [
        "# Podcast evaluation report", "",
        f"**{settings['title']}** contains {word_count:,} authored spoken words in {len(rows)} dialogue turns. All speech was inferred locally through VoiceStudio's Sherpa adapter and audiobook core. The two final editions meet the requested duration and signal targets.", "",
        "| Measurement | Observed result |", "| --- | --- |",
        "| Models and revisions | Piper Ryan high and Cori high float32 ONNX. Official Sherpa `tts-models` release assets identified by exact SHA256 in `model_inventory.json`. The release tag is mutable. |",
        "| Selection rationale | Full-precision high-tier Piper presets matched the requested speaker roles and were available from official GitHub assets. Hugging Face weight retrieval was blocked, limiting other engine trials. Desktop Kokoro loading also requires an adapter correction. No perceptual ranking of all repository engines was established. |",
        "| Parameter count | Exact training counts unverified. Exported initializer elements measured at 28,290,806 for Ryan and 28,314,907 for Cori, including fixed buffers and constants. |",
        "| Licensing evidence | Ryan model card declares RyanSpeech CC BY-NC-SA 4.0. Cori card declares public-domain LibriVox source recordings. This is a noncommercial evaluation. Archived cards preserve the available terms. |",
        f"| Hardware | Five allocated AMD EPYC 9V74 vCPUs, {settings['environment']['ram_bytes']/gi:.2f} GiB RAM, Linux, no exposed GPU. |",
        f"| CPU and GPU usage | Episode inference averaged {cpu_percent:.2f}% process CPU, approximately {cpu_percent/100:.2f} core out of five. GPU unused. |",
        f"| Peak inference RAM and VRAM | Sampled process RSS {benchmark['peak_inference_rss_bytes']/gi:.3f} GiB. VRAM not applicable. |",
        f"| Mastering RAM | Sampled summed process-tree RSS {master_resources['peak_summed_process_tree_rss_bytes']/gi:.3f} GiB. Shared pages can be counted repeatedly. |",
        f"| Final audio duration | {duration:.3f} seconds, approximately {duration/60:.3f} minutes. |",
        f"| Native raw duration and pacing | {raw_duration:.3f} seconds. Mastered tempo ratio {mastering['tempo_ratio']:.6f}, preserving pitch, with no silence padding. |",
        f"| Episode generation time | {total_seconds:.3f} seconds including initial generation and two-turn refinement. Downloads, auditions, calibration, ASR and mastering excluded. |",
        f"| Mastering time | {master_resources['wall_seconds']:.3f} seconds including FFmpeg and signal checks. |",
        f"| Real-time factor | {benchmark['real_time_factor_native_audio']:.4f} against native audio, {benchmark['real_time_factor_final_audio']:.4f} against final audio. |",
        f"| Segment results | {len(segments)} successful final turns, zero failed final turns, {benchmark['inference_retries']} inference retries. Two turns deliberately refined. |",
        "| Sample rate and format | Native mono float32 WAV at 22,050 Hz. Stereo PCM24 WAV and 192 kbit/s MP3 delivery at 48,000 Hz. Resampling adds no source fidelity. |",
        f"| Transcription accuracy | Whisper base.en WER {100*base['word_error_rate']:.4f}% ({base['errors']}/{base['reference_words']} normalized words), tiny.en WER {100*tiny['word_error_rate']:.4f}% ({tiny['errors']}/{tiny['reference_words']}). Both cover all 101 final segments. |",
        "| Speaker distinction | Separate fixed models throughout. Preview median pitch estimates were approximately 143 Hz for Alex and 200 Hz for Maya. Perceptual identity consistency remains unevaluated. |",
        f"| Cache recovery | Deliberate interruption exercised, {features['resume_cache_hits']} span reused on recovery, {features['repeat_cache_hits']} cache hits on repeat. Maximum repeat difference {features['cached_repeat_max_absolute_difference']:.8f}, approximately one PCM16 quantization step. |",
        "| Source verification | Reliable institutional and publication references are listed in `sources.md`. Current online full text was inaccessible through the proxy. |",
        "", "| Output | Duration, s | Size, MiB | LUFS-I | True peak, dBTP | Decode |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, result in files.items():
        report.append(f"| {name} | {result['duration_seconds']:.3f} | {result['file_bytes']/1024**2:.2f} | {result['loudness']['input_i']:.2f} | {result['loudness']['input_tp']:.2f} | Passed |")
    report.extend(["", "All four files decoded successfully with zero nonfinite or full-scale samples. The quiet-run measurements are recorded per file in `benchmark_results.json`.", "",
                   "| Feature outcome | Evidence |", "| --- | --- |"])
    report.append("| Passed | " + ". ".join(passed) + ". |")
    report.append("| Failed and corrected | Initial pronunciation respelling produced 50% ASR disagreement on a six-word sample. A revised respelling with context recovered all words under tiny.en and base.en. Original samples and results remain available. Turn 91 was simplified after an ambiguous short phrase and then recovered with zero WER. |")
    report.append("| Blocked | Invisible AudioSeal embedding and live scientific-source retrieval received HTTP403 from network policy. |")
    report.append("| Unsupported | " + ", ".join(unsupported) + ". |")
    report.append("| Untested or uncertain | " + " ".join(limitations[2:]) + " |")
    report.extend(["", "The 64-word model comparison uses the same text in both configurations. At native speed 0.65, Piper produced about 28.1 seconds and VCTK about 28.3 seconds. Base.en WER was 1.5625% for Piper and 10.9375% for VCTK. These are two model configurations of the same repository engine. This comparison measures recognizer agreement and runtime behavior.", "",
                   "The selected models give Alex a US male preset and Maya a UK female preset. Neural conversational reactions and performance direction remain outside this adapter's capabilities. No human listening score or professional-platform comparison was measured.", "",
                   "| Finding | Improvement supported by this evaluation |", "| --- | --- |",
                   "| Sherpa documentation advertises Kokoro, while the desktop adapter constructs VITS configuration exclusively. | Add model-family-aware configuration in a separate code change and validate real Kokoro inference. |",
                   "| Repository span caching writes PCM16 and introduces a small quantization difference on reuse. | Offer float-preserving cache storage for original-quality evaluation. |",
                   "| AudioSeal retrieval failed under the current policy. | Permit the required destination and preload verified assets before repeating provenance checks. |",
                   "| Pronunciation quality depended on the respelling. | Preview individual overrides with context and retain failed trials for comparison. |",
                   "| Perceptual naturalness remains unmeasured. | Conduct blinded human listening of raw samples and the clean episode before ranking voice quality. |", "",
                   "The raw conversation and segment files preserve native sample rate. The cinematic bed contains original filtered noise, synthetic birdlike chirps, and synthesized music. It uses no field recordings or third-party music. Subtitle cues interpolate within measured turns. Chapter positions follow the mastered timeline.", "",
                   "Exact generation, recovery, mastering, and ASR commands are in `README.md`. Model hashes and cards are in `model_inventory.json` and `model_cards/`. No tracked application files were changed or committed.", ""])
    (ROOT / "quality_report.md").write_text("\n".join(report))
    required = ["amazon_rainforest_clean.wav", "amazon_rainforest_clean.mp3",
                "amazon_rainforest_cinematic.wav", "amazon_rainforest_cinematic.mp3",
                "podcast_script.txt", "dialogue.json", "transcript.srt", "chapters.json",
                "voice_alex_preview.wav", "voice_maya_preview.wav", "generation_settings.json",
                "benchmark_results.json", "quality_report.md", "sources.md", "run_podcast.py", "README.md"]
    assert all((ROOT / name).stat().st_size > 0 for name in required)
    write("deliverable_validation.json", {"required_files": required, "all_present_and_nonempty": True,
                                          "final_duration_passed": True, "ordered_segments": len(segments)})
    print(f"Validated {len(required)} required files; final duration {duration:.3f}s")


if __name__ == "__main__":
    main()
