"""URL 판별 및 yt-dlp 오디오 다운로드 모듈."""

import os
import re
import subprocess
import sys


def is_url(text: str) -> bool:
    return re.match(r"^https?://", text.strip()) is not None


def download_audio(url: str, workdir: str) -> str:
    """yt-dlp로 유튜브 등에서 오디오만 다운로드하고 파일 경로 반환"""
    out_template = os.path.join(workdir, "audio.%(ext)s")
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "bestaudio[ext=m4a]/bestaudio/best",
        "--no-playlist",
        "-o", out_template,
        url,
    ]
    print(f"다운로드 중: {url}")
    subprocess.run(cmd, check=True)
    for name in os.listdir(workdir):
        if name.startswith("audio."):
            return os.path.join(workdir, name)
    raise FileNotFoundError("다운로드된 오디오 파일을 찾을 수 없습니다.")

def download_video(url: str, workdir: str) -> str:
    """시각 분석용: 영상 포함 전체 다운로드 (오디오 전용보다 용량 큼)."""
    out_template = os.path.join(workdir, "video.%(ext)s")
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "-f", "best[ext=mp4]/best",
        "--no-playlist",
        "-o", out_template,
        url,
    ]
    print(f"다운로드 중(영상 포함): {url}")
    subprocess.run(cmd, check=True)
    for name in os.listdir(workdir):
        if name.startswith("video."):
            return os.path.join(workdir, name)
    raise FileNotFoundError("다운로드된 영상 파일을 찾을 수 없습니다.")