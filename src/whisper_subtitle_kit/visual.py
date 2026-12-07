"""무성(음성 없는) 영상 시각 분석 모듈.

음성 트랙이 없거나 인식 결과가 없는 영상을 장면 전환 감지로 분석해,
자막과 같은 세그먼트 형태({start, end, text, image})로 반환한다.
장면 전환이 거의 없는 정적 영상은 고정 간격 프레임 추출로 폴백.

요구사항: ffmpeg / ffprobe (PATH)
"""

import base64
import math
import os
import re
import shutil
import subprocess
import tempfile


def _sh(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def has_audio(path: str) -> bool:
    """ffprobe로 오디오 스트림 존재 여부 확인."""
    r = _sh(["ffprobe", "-v", "error", "-select_streams", "a",
             "-show_entries", "stream=codec_type", "-of", "csv=p=0", path])
    return "audio" in (r.stdout or "")


def video_duration(path: str) -> float | None:
    r = _sh(["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", path])
    try:
        return float(r.stdout.strip())
    except Exception:
        return None


def _to_data_uri(jpg_path: str) -> str:
    with open(jpg_path, "rb") as f:
        return "data:image/jpeg;base64," + base64.b64encode(f.read()).decode()


def _extract(path: str, vf: str, frames_dir: str) -> list[float]:
    """vf 필터로 프레임 추출, showinfo stderr에서 각 프레임의 pts_time 파싱."""
    r = _sh(["ffmpeg", "-y", "-v", "info", "-i", path,
             "-vf", vf + ",showinfo", "-vsync", "vfr",
             os.path.join(frames_dir, "s%04d.jpg")])
    return [float(m) for m in re.findall(r"pts_time:([\d.]+)", r.stderr or "")]


def detect_scene_segments(path: str, threshold: float = 0.3, width: int = 320,
                          max_scenes: int = 200, min_scenes: int = 4,
                          fallback_interval: int = 10) -> list[dict]:
    """장면 전환 감지 -> [{start, end, text, image(dataURI)}] 세그먼트 목록.

    - 첫 프레임(t=0)은 항상 포함
    - 감지 장면이 min_scenes 미만이면 fallback_interval초 간격 추출로 폴백
    - max_scenes 초과분은 균등 샘플링으로 축약
    """
    dur = video_duration(path) or 0.0
    frames_dir = tempfile.mkdtemp(prefix="scenes_")
    try:
        # 1차: 장면 전환 감지 (+첫 프레임)
        vf = f"select='eq(n,0)+gt(scene,{threshold})',scale={width}:-1"
        times = _extract(path, vf, frames_dir)

        # 폴백: 전환이 거의 없는 정적 영상 -> 고정 간격
        mode = "scene"
        if len(times) < min_scenes and dur > fallback_interval:
            shutil.rmtree(frames_dir, ignore_errors=True)
            frames_dir = tempfile.mkdtemp(prefix="scenes_")
            vf = f"fps=1/{fallback_interval},scale={width}:-1"
            times = _extract(path, vf, frames_dir)
            mode = "interval"

        files = sorted(f for f in os.listdir(frames_dir) if f.endswith(".jpg"))
        n = min(len(files), len(times))
        pairs = list(zip(times[:n], files[:n]))

        # 상한 초과 시 균등 샘플링
        if len(pairs) > max_scenes:
            idx = [round(i * (len(pairs) - 1) / (max_scenes - 1))
                   for i in range(max_scenes)]
            pairs = [pairs[i] for i in sorted(set(idx))]

        segs = []
        for i, (t, fn) in enumerate(pairs):
            end = pairs[i + 1][0] if i + 1 < len(pairs) else max(dur, t + 1)
            label = "장면" if mode == "scene" else "구간"
            segs.append({
                "start": t,
                "end": end,
                "text": f"[{label} {i + 1}]",
                "image": _to_data_uri(os.path.join(frames_dir, fn)),
            })
        return segs
    finally:
        shutil.rmtree(frames_dir, ignore_errors=True)
