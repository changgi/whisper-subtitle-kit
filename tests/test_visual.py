"""visual 모듈 테스트 — ffmpeg 없이 파싱 로직만 검증한다."""

from __future__ import annotations

import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from whisper_subtitle_kit import visual  # noqa: E402


def test_has_audio_parses_ffprobe_csv(monkeypatch):
    monkeypatch.setattr(visual, "_sh", lambda cmd: SimpleNamespace(stdout="audio\n", stderr=""))
    assert visual.has_audio("x.mp4") is True

    monkeypatch.setattr(visual, "_sh", lambda cmd: SimpleNamespace(stdout="video\n", stderr=""))
    assert visual.has_audio("x.mp4") is False


def test_video_duration_parses_float(monkeypatch):
    monkeypatch.setattr(visual, "_sh", lambda cmd: SimpleNamespace(stdout="123.45\n", stderr=""))
    assert visual.video_duration("x.mp4") == 123.45


def test_video_duration_returns_none_on_garbage(monkeypatch):
    monkeypatch.setattr(visual, "_sh", lambda cmd: SimpleNamespace(stdout="N/A\n", stderr=""))
    assert visual.video_duration("x.mp4") is None


def test_scene_detection_uses_pts_times(tmp_path, monkeypatch):
    """선택 필터 출력의 pts_time 을 그대로 세그먼트로 만든다."""
    import os

    frames = tmp_path / "f"
    frames.mkdir()
    for i in range(4):
        (frames / f"s{i + 1:04d}.jpg").write_bytes(b"\xff\xd8\xff\xd9")

    calls = {"n": 0}

    def fake_sh(cmd):
        calls["n"] += 1
        if "-show_entries" in cmd:          # video_duration
            return SimpleNamespace(stdout="40.0\n", stderr="")
        # 프레임 추출 — 4개 프레임
        return SimpleNamespace(
            stdout="",
            stderr="[showinfo] pts_time:0\n[showinfo] pts_time:10\n"
                   "[showinfo] pts_time:20\n[showinfo] pts_time:30\n",
        )

    monkeypatch.setattr(visual, "_sh", fake_sh)
    monkeypatch.setattr(visual.tempfile, "mkdtemp", lambda **kw: str(frames))
    monkeypatch.setitem(os.environ, "TMP", str(tmp_path))

    segs = visual.detect_scene_segments("x.mp4", threshold=0.3)
    assert len(segs) >= 3
    assert segs[0]["start"] == 0.0
    assert all(s["end"] >= s["start"] for s in segs)
    assert all(s["image"].startswith("data:image/jpeg;base64,") for s in segs)
    assert "장면" in segs[0]["text"]
