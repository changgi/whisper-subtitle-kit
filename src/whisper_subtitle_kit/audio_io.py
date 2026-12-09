"""오디오 읽기 — faster-whisper 에게 **배열**을 넘긴다.

왜 파일 경로를 그대로 넘기지 않나
    faster-whisper 는 경로를 받으면 내부적으로 PyAV(av)로 디코딩한다. av 19 에서
    `metadata_errors` 인자가 사라지면서 faster-whisper 1.2.1 과 맞지 않아
    `TypeError: open() got an unexpected keyword argument 'metadata_errors'` 로 죽는다
    (2026-12-09 실측). 우리는 ffmpeg 로 직접 16kHz 모노 float32 를 만들어 넘겨
    av 버전과 무관하게 동작시킨다. 이미 16kHz 모노 WAV 면 wave 모듈로 읽어
    ffmpeg 호출도 아낀다.
"""

from __future__ import annotations

import shutil
import subprocess
import wave
from pathlib import Path

import numpy as np

TARGET_RATE = 16000


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None


def _read_wav_16k_mono(path: Path) -> np.ndarray | None:
    try:
        with wave.open(str(path), "rb") as w:
            if w.getframerate() != TARGET_RATE or w.getnchannels() != 1:
                return None
            if w.getsampwidth() != 2:
                return None
            pcm = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
    except (wave.Error, EOFError, OSError):
        return None
    return pcm.astype(np.float32) / 32768.0


def load_audio_16k(path: str | Path) -> np.ndarray:
    """미디어(영상/오디오) → 16kHz 모노 float32 배열(-1.0~1.0)."""
    path = Path(path)
    if path.suffix.lower() == ".wav":
        fast = _read_wav_16k_mono(path)
        if fast is not None:
            return fast
    if not ffmpeg_available():
        raise RuntimeError(
            "ffmpeg 가 필요합니다 (오디오 디코딩). "
            "Windows: winget install Gyan.FFmpeg · macOS: brew install ffmpeg")
    cmd = ["ffmpeg", "-v", "error", "-i", str(path), "-vn",
           "-ac", "1", "-ar", str(TARGET_RATE), "-f", "f32le", "-"]
    proc = subprocess.run(cmd, capture_output=True)
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", "replace").strip()[-300:]
        raise RuntimeError(f"오디오 디코딩 실패: {err}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()
