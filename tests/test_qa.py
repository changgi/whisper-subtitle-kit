"""subtitle_qa 하네스 테스트 — 통과/반려 판정이 규칙대로 나오는지."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
QA = ROOT / "scripts" / "subtitle_qa.py"


def srt(cues: list[tuple[float, float, str]]) -> str:
    def ts(t: float) -> str:
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    out = []
    for i, (a, b, text) in enumerate(cues, start=1):
        out.append(f"{i}\n{ts(a)} --> {ts(b)}\n{text}\n")
    return "\n".join(out)


def run(path: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(QA), str(path), *args],
                          capture_output=True, text=True)


def test_good_subtitle_passes(tmp_path: Path):
    p = tmp_path / "good.srt"
    p.write_text(srt([
        (0, 2.5, "첫 번째 자막입니다."),
        (2.8, 6.0, "두 번째 자막은 조금 더 길지만 기준 안에 있습니다."),
        (6.3, 9.0, "세 번째 자막입니다."),
    ]), encoding="utf-8")
    r = run(p)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "PASS" in r.stdout


def test_overlap_is_rejected(tmp_path: Path):
    p = tmp_path / "overlap.srt"
    p.write_text(srt([(0, 4.0, "겹치는 자막"), (3.0, 6.0, "다음 자막")]), encoding="utf-8")
    r = run(p)
    assert r.returncode == 1
    assert "R1" in r.stdout


def test_cps_limit(tmp_path: Path):
    p = tmp_path / "fast.srt"
    p.write_text(srt([(0, 1.0, "아주 빠르게 지나가는 아주 긴 자막 텍스트입니다 정말로")]), encoding="utf-8")
    r = run(p)
    assert r.returncode == 1
    assert "R2" in r.stdout


def test_long_line_limit(tmp_path: Path):
    p = tmp_path / "long.srt"
    p.write_text(srt([(0, 10.0, "가" * 50)]), encoding="utf-8")
    r = run(p)
    assert r.returncode == 1
    assert "R3" in r.stdout


def test_bom_is_rejected(tmp_path: Path):
    p = tmp_path / "bom.srt"
    p.write_bytes(b"\xef\xbb\xbf" + srt([(0, 2, "자막")]).encode("utf-8"))
    r = run(p)
    assert r.returncode == 1
    assert "BOM" in r.stdout


def test_vtt_parsing(tmp_path: Path):
    p = tmp_path / "a.vtt"
    p.write_text("WEBVTT\n\n1\n00:00:00.000 --> 00:00:02.000\n자막 하나\n", encoding="utf-8")
    r = run(p)
    assert r.returncode == 0, r.stdout
    assert "자막 1개" in r.stdout


def test_json_report(tmp_path: Path):
    p = tmp_path / "good.srt"
    p.write_text(srt([(0, 2.5, "자막")]), encoding="utf-8")
    out = tmp_path / "r.json"
    r = run(p, "--json", str(out))
    assert r.returncode == 0
    assert out.exists()
    assert '"ok": true' in out.read_text(encoding="utf-8")
