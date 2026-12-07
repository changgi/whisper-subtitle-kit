"""formats 모듈 테스트 — 타임스탬프·출력 형식·이스케이프."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from whisper_subtitle_kit.formats import (  # noqa: E402
    save_all, ts_simple, ts_srt, ts_vtt,
)


def test_timestamp_formats():
    assert ts_srt(0) == "00:00:00,000"
    assert ts_srt(3661.5) == "01:01:01,500"
    assert ts_vtt(3661.5) == "01:01:01.500"
    assert ts_simple(3661.9) == "01:01:01"


def test_timestamp_rounding_is_stable():
    # 반올림 경계에서 ",1000" 같은 잘못된 표기가 나오면 안 된다 (분/초로 올림)
    assert ts_srt(59.9996) == "00:01:00,000"
    assert ts_vtt(59.9996) == "00:01:00.000"


SEGS = [
    {"start": 0.0, "end": 2.5, "text": "첫 번째 자막"},
    {"start": 2.8, "end": 6.0, "text": "두 번째 <자막> & 특수문자"},
]


def test_save_all_creates_four_formats(tmp_path: Path):
    base = str(tmp_path / "out")
    saved = save_all(SEGS, base, "테스트 제목", "src.mp4", "ko")
    assert len(saved) == 4
    for ext in ("srt", "vtt", "md", "html"):
        p = Path(f"{base}.{ext}")
        assert p.exists() and p.stat().st_size > 0


def test_srt_structure(tmp_path: Path):
    base = str(tmp_path / "out")
    save_all(SEGS, base, "t", "src", "ko")
    text = Path(base + ".srt").read_text(encoding="utf-8")
    assert text.startswith("1\n00:00:00,000 --> 00:00:02,500\n")
    assert "2\n00:00:02,800 --> 00:00:06,000" in text
    # 빈 줄로 큐가 구분된다
    assert text.count("\n\n") >= 2


def test_vtt_header(tmp_path: Path):
    base = str(tmp_path / "out")
    save_all(SEGS, base, "t", "src", "ko")
    text = Path(base + ".vtt").read_text(encoding="utf-8")
    assert text.startswith("WEBVTT\n\n")
    assert "00:00:00.000 --> 00:00:02.500" in text


def test_html_escapes_special_characters(tmp_path: Path):
    base = str(tmp_path / "out")
    save_all(SEGS, base, "t", "src", "ko")
    html = Path(base + ".html").read_text(encoding="utf-8")
    assert "&lt;자막&gt;" in html
    assert "&amp; 특수문자" in html
    assert "<자막>" not in html
    assert "</html>" in html


def test_markdown_contains_fulltext(tmp_path: Path):
    base = str(tmp_path / "out")
    save_all(SEGS, base, "제목", "src.mp4", "ko")
    md = Path(base + ".md").read_text(encoding="utf-8")
    assert "# 제목" in md
    assert "[00:00:00]" in md
    assert "전체 텍스트" in md
    assert "첫 번째 자막 두 번째" in md


def test_visual_segments_have_image_html(tmp_path: Path):
    segs = [{"start": 0.0, "end": 5.0, "text": "[장면 1]", "image": "data:image/jpeg;base64,AAA"}]
    base = str(tmp_path / "out")
    save_all(segs, base, "t", "src", "visual")
    html = Path(base + ".html").read_text(encoding="utf-8")
    assert 'src="data:image/jpeg;base64,AAA"' in html
    assert 'loading="lazy"' in html
