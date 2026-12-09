"""audio_io 테스트 — 오디오를 배열로 읽는 경로(av 호환 문제 우회).

faster-whisper 에 경로를 넘기면 av 19 에서 깨진다(metadata_errors). 우리는 ffmpeg 로
16kHz 모노 float32 를 만들어 넘기므로 av 버전과 무관하다. 여기서는 그 읽기만 검증한다
(모델은 내려받지 않는다).
"""

from __future__ import annotations

import shutil
import subprocess
import sys
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from whisper_subtitle_kit.audio_io import load_audio_16k  # noqa: E402


def write_wav(path: Path, seconds: float, rate: int = 16000, channels: int = 1,
              freq: float = 440.0) -> Path:
    n = int(seconds * rate)
    t = np.arange(n) / rate
    y = (0.3 * np.sin(2 * np.pi * freq * t) * 32767).astype(np.int16)
    if channels == 2:
        y = np.stack([y, y], axis=1).reshape(-1)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(y.tobytes())
    return path


def test_reads_16k_mono_wav_directly(tmp_path):
    p = write_wav(tmp_path / "a.wav", 1.0)
    audio = load_audio_16k(p)
    assert audio.dtype == np.float32
    assert abs(len(audio) - 16000) < 5
    assert 0.2 < float(np.max(np.abs(audio))) <= 1.0


def test_value_range_is_normalised(tmp_path):
    p = write_wav(tmp_path / "a.wav", 0.5)
    audio = load_audio_16k(p)
    assert float(np.max(np.abs(audio))) <= 1.0
    assert float(np.max(np.abs(audio))) > 0.1


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 없음")
def test_resamples_stereo_44k_via_ffmpeg(tmp_path):
    p = write_wav(tmp_path / "b.wav", 1.0, rate=44100, channels=2)
    audio = load_audio_16k(p)
    assert audio.dtype == np.float32
    assert abs(len(audio) - 16000) < 400        # 리샘플 오차 허용


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg 없음")
def test_reads_video_container(tmp_path):
    wav = write_wav(tmp_path / "c.wav", 1.0, rate=44100, channels=2)
    mp4 = tmp_path / "c.mp4"
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "testsrc2=size=160x120:rate=15:duration=1",
                    "-i", str(wav), "-shortest", "-c:v", "libx264", "-preset", "ultrafast",
                    "-c:a", "aac", str(mp4)], check=True, capture_output=True)
    audio = load_audio_16k(mp4)
    assert len(audio) > 15000


def test_missing_ffmpeg_message(tmp_path, monkeypatch):
    from whisper_subtitle_kit import audio_io

    monkeypatch.setattr(audio_io, "ffmpeg_available", lambda: False)
    bogus = tmp_path / "x.mp3"
    bogus.write_bytes(b"\x00\x01")
    with pytest.raises(RuntimeError) as exc:
        audio_io.load_audio_16k(bogus)
    assert "ffmpeg" in str(exc.value)
