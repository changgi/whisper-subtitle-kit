"""HTML 산출물용 미디어 임베드 모듈.

원본 미디어에서 파형 이미지와 재생용 오디오를 추출해 data URI로 반환한다.
긴 강의 영상의 HTML이 비대해지지 않도록 오디오 내장에는 길이 상한을 둔다.
ffmpeg가 없으면 조용히 빈 결과를 반환한다 (HTML은 임베드 없이 생성됨).
"""

import base64
import os
import shutil
import tempfile

from .visual import _sh, ffmpeg_available, video_duration


def _uri(path: str, mime: str) -> str:
    with open(path, "rb") as f:
        return f"data:{mime};base64," + base64.b64encode(f.read()).decode()


def audio_embed(media_path: str, max_embed_secs: int = 600,
                wave_size: str = "900x160") -> dict:
    """파형 PNG는 항상, 재생용 오디오는 길이 상한 이내일 때만 추출.

    반환: {"wave_uri": ..., "audio_uri": ..., "note": ...} (가능한 항목만)
    """
    if not ffmpeg_available():
        return {}
    out = {}
    dur = video_duration(media_path)
    tmpdir = tempfile.mkdtemp(prefix="embed_")
    try:
        # 1) 파형 이미지 (용량 작음 — 항상 생성)
        wave = os.path.join(tmpdir, "wave.png")
        r = _sh(["ffmpeg", "-y", "-v", "error", "-i", media_path,
                 "-filter_complex", f"showwavespic=s={wave_size}:colors=#4a6fa5",
                 wave])
        if r.returncode == 0 and os.path.exists(wave):
            out["wave_uri"] = _uri(wave, "image/png")

        # 2) 재생용 오디오 (상한 이내일 때만 내장)
        if dur and dur <= max_embed_secs:
            mp3 = os.path.join(tmpdir, "a.mp3")
            r = _sh(["ffmpeg", "-y", "-v", "error", "-i", media_path, "-vn",
                     "-ac", "1", "-ar", "22050", "-b:a", "48k", mp3])
            if r.returncode == 0 and os.path.exists(mp3):
                out["audio_uri"] = _uri(mp3, "audio/mpeg")
            else:   # mp3 인코더 없는 빌드 폴백: wav
                wav = os.path.join(tmpdir, "a.wav")
                r = _sh(["ffmpeg", "-y", "-v", "error", "-i", media_path, "-vn",
                         "-ac", "1", "-ar", "16000", wav])
                if r.returncode == 0 and os.path.exists(wav):
                    out["audio_uri"] = _uri(wav, "audio/wav")
        elif dur:
            out["note"] = (f"음성 길이 {dur:.0f}초 — 내장 상한({max_embed_secs}초) "
                           f"초과로 플레이어는 생략 (파형만 표시)")
        return out
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)
