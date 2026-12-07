#!/usr/bin/env python3
"""subtitle_qa.py — 자막 품질 게이트 (SRT / VTT)
==================================================
납품 전 자막 파일을 규칙으로 검사한다. 사람이 눈으로 보는 검수를 대체하지 않고,
**기계가 잡을 수 있는 결함을 먼저 없애는** 게 목적이다.

    python3 scripts/subtitle_qa.py out/강의.srt
    python3 scripts/subtitle_qa.py out/*.vtt --json report.json
    python3 scripts/subtitle_qa.py out/강의.srt --max-cps 18 --max-chars 38

규칙 (기본값)
    R1  시간 역전·중복 금지          (end > start, 다음 start >= 이전 end)
    R2  초당 글자 수 ≤ 20            (한국어 기준 읽기 속도)
    R3  한 자막 ≤ 42자 · 최대 2줄
    R4  자막 사이 간격 ≥ 0.06초      (붙어 있는 자막은 깜빡임을 만든다)
    R5  빈 자막 금지
    R6  자막 1개 최소 0.5초 이상      (너무 짧으면 읽을 수 없다)
    R7  BOM 없는 UTF-8

종료 코드 0 = 통과, 1 = 반려(위반 있음), 2 = 사용법/파싱 오류
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

SRT_TIME = re.compile(
    r"(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})\s*-->\s*(\d{1,2}):(\d{2}):(\d{2})[,.](\d{1,3})"
)


@dataclass
class Cue:
    index: int
    start: float
    end: float
    text: str
    line: int = 0


@dataclass
class Result:
    path: str
    cues: int = 0
    violations: list[dict] = field(default_factory=list)
    stats: dict = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.violations


def _secs(h: str, m: str, s: str, ms: str) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms.ljust(3, "0")) / 1000


def parse(path: Path) -> list[Cue]:
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("BOM 이 있는 UTF-8 입니다 (BOM 없는 UTF-8 로 저장하세요)")
    text = raw.decode("utf-8")
    if path.suffix.lower() == ".vtt":
        text = re.sub(r"^WEBVTT.*?(\r?\n){2}", "", text, flags=re.S)

    cues: list[Cue] = []
    blocks = re.split(r"\r?\n\r?\n+", text.strip())
    for b in blocks:
        lines = [ln for ln in b.splitlines() if ln.strip() != ""]
        if not lines:
            continue
        time_line = next((ln for ln in lines if "-->" in ln), None)
        if not time_line:
            continue
        m = SRT_TIME.search(time_line)
        if not m:
            raise ValueError(f"시간 형식을 읽을 수 없습니다: {time_line!r}")
        start = _secs(*m.groups()[:4])
        end = _secs(*m.groups()[4:])
        body = "\n".join(lines[lines.index(time_line) + 1:]).strip()
        cues.append(Cue(index=len(cues) + 1, start=start, end=end, text=body))
    return cues


def check(cues: list[Cue], max_cps: float, max_chars: int, min_gap: float,
          min_dur: float) -> tuple[list[dict], dict]:
    v: list[dict] = []
    cps_values, lengths, gaps = [], [], []

    for i, c in enumerate(cues):
        if c.end <= c.start:
            v.append({"rule": "R1", "cue": c.index, "msg": f"끝 시간이 시작보다 빠릅니다 ({c.start}→{c.end})"})
        dur = c.end - c.start
        if dur < min_dur:
            v.append({"rule": "R6", "cue": c.index, "msg": f"자막 길이 {dur:.2f}초 < {min_dur}초"})
        chars = len(c.text.replace("\n", ""))
        lengths.append(chars)
        if not c.text.strip():
            v.append({"rule": "R5", "cue": c.index, "msg": "빈 자막"})
            continue
        if chars > max_chars:
            v.append({"rule": "R3", "cue": c.index, "msg": f"{chars}자 > {max_chars}자"})
        line_count = len([ln for ln in c.text.splitlines() if ln.strip()])
        if line_count > 2:
            v.append({"rule": "R3", "cue": c.index, "msg": f"{line_count}줄 > 2줄"})
        if dur > 0:
            cps = chars / dur
            cps_values.append(cps)
            if cps > max_cps:
                v.append({"rule": "R2", "cue": c.index, "msg": f"CPS {cps:.1f} > {max_cps}"})

        if i + 1 < len(cues):
            gap = cues[i + 1].start - c.end
            gaps.append(gap)
            if gap < -0.001:
                v.append({"rule": "R1", "cue": c.index, "msg": f"다음 자막과 겹칩니다 ({gap:.2f}초)"})
            elif gap < min_gap:
                v.append({"rule": "R4", "cue": c.index, "msg": f"간격 {gap:.2f}초 < {min_gap}초"})

    stats = {
        "cues": len(cues),
        "duration": round(cues[-1].end, 2) if cues else 0,
        "cps_avg": round(sum(cps_values) / len(cps_values), 2) if cps_values else 0,
        "cps_max": round(max(cps_values), 2) if cps_values else 0,
        "chars_avg": round(sum(lengths) / len(lengths), 1) if lengths else 0,
        "chars_max": max(lengths) if lengths else 0,
        "gap_min": round(min(gaps), 2) if gaps else None,
    }
    return v, stats


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="자막 품질 게이트")
    ap.add_argument("files", nargs="+", help="검사할 .srt / .vtt 파일")
    ap.add_argument("--max-cps", type=float, default=20.0)
    ap.add_argument("--max-chars", type=int, default=42)
    ap.add_argument("--min-gap", type=float, default=0.06)
    ap.add_argument("--min-dur", type=float, default=0.5)
    ap.add_argument("--json", help="결과를 JSON 으로 저장")
    args = ap.parse_args(argv[1:])

    results: list[Result] = []
    failed = False
    for f in args.files:
        p = Path(f)
        try:
            cues = parse(p)
        except (OSError, ValueError) as exc:
            print(f"[ERROR] {p}: {exc}")
            results.append(Result(path=str(p)))
            failed = True
            continue
        v, stats = check(cues, args.max_cps, args.max_chars, args.min_gap, args.min_dur)
        r = Result(path=str(p), cues=len(cues), violations=v, stats=stats)
        results.append(r)
        mark = "PASS" if r.ok else "FAIL"
        print(f"[{mark}] {p.name}: 자막 {len(cues)}개 · CPS 최대 {stats['cps_max']} · "
              f"최장 {stats['chars_max']}자 · 위반 {len(v)}건")
        for item in v[:8]:
            print(f"        - {item['rule']} #{item['cue']}: {item['msg']}")
        if len(v) > 8:
            print(f"        … 외 {len(v) - 8}건")
        failed = failed or not r.ok

    if args.json:
        Path(args.json).write_text(
            json.dumps([r.__dict__ | {"ok": r.ok} for r in results], ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        print(f"JSON: {args.json}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
