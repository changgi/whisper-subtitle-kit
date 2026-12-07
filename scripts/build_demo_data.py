#!/usr/bin/env python3
"""build_demo_data.py — 자막 4종 출력 + 품질 지표 생성
========================================================
강의 자막 표본(한국어)을 실제 `formats` 모듈로 SRT·VTT·MD·HTML 로 저장한 뒤,
그 결과를 `docs/data/demo.json` 에 담는다. 사이트는 이 파일의 문자열을 그대로 보여준다.

    python3 scripts/build_demo_data.py

자막 품질 지표(CPS·줄 길이·간격)는 검수 하네스(`skills/subtitle-qa`)가 쓰는 기준과 같다.
"""

from __future__ import annotations

import json
import sys
import tempfile
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from whisper_subtitle_kit.formats import (  # noqa: E402
    save_all, ts_srt, ts_vtt,
)

TITLE = "생성형 AI 시대의 기록관리 — 1교시: 무엇이 바뀌는가"
SOURCE = "lecture-ai-records-01.mp4"

# 실제 강의 자막을 옮긴 표본 (Whisper 출력 형태: 문장 단위, 구두점 포함)
SEGMENTS = [
    "안녕하십니까. 오늘부터 세 차례에 걸쳐 이야기하겠습니다.",
    "주제는 생성형 AI 시대의 기록관리입니다.",
    "먼저 질문 하나로 시작하죠.",
    "여러분 부서에서 지난 한 해 생산한 기록물은 몇 건입니까?",
    "아마 정확한 숫자를 바로 답할 수 있는 분은 많지 않을 겁니다.",
    "그런데 이 숫자를 묻는 이유가 있습니다.",
    "기록관리의 첫 단계는 언제나 현황 파악이기 때문입니다.",
    "AI는 이 현황 파악을 아주 빠르게 바꿉니다.",
    "분류하고, 요약하고, 이상한 것을 찾아냅니다.",
    "여기서 중요한 구분이 하나 있습니다.",
    "AI가 하는 일과 담당자가 하는 일은 다릅니다.",
    "AI는 후보를 만들고, 사람은 판단합니다.",
    "이 순서가 뒤집히면 기록물의 신뢰성이 무너집니다.",
    "이관 기록물의 목록을 AI가 자동으로 만들었다고 합시다.",
    "목록이 정확한지 확인하는 일은 여전히 사람의 몫입니다.",
    "표본 검사, 원본 대조, 그리고 책임 서명입니다.",
    "그래서 오늘의 결론을 미리 말하면 이렇습니다.",
    "AI는 속도를 올리고, 사람은 기준을 지킵니다.",
    "두 번째 시간에는 실제 도구를 다룹니다.",
    "오늘은 개념과 사례까지만 보겠습니다.",
    "사례를 하나 보시죠.",
    "어떤 기관은 30년치 문서를 AI로 분류했습니다.",
    "처음엔 정확도가 60%였습니다.",
    "사람이 검수한 1만 건을 다시 학습에 넣자 85%까지 올라갔습니다.",
    "여기서 배울 점은 데이터입니다.",
    "좋은 AI는 좋은 훈련 데이터에서 나옵니다.",
    "그 데이터는 기록관리 조직이 이미 가지고 있습니다.",
    "마지막으로 오늘의 과제입니다.",
    "우리 부서에서 반복되는 판단 세 가지를 적어 오시면 됩니다.",
    "다음 시간에 그 세 가지를 함께 설계하겠습니다.",
    "수고하셨습니다.",
]


def metrics(segs: list[dict]) -> dict:
    if not segs:
        return {}
    durations = [s["end"] - s["start"] for s in segs]
    cps = [(len(s["text"]) / d) if d > 0 else 0 for s, d in zip(segs, durations)]
    lengths = [len(s["text"]) for s in segs]
    gaps = [segs[i + 1]["start"] - segs[i]["end"] for i in range(len(segs) - 1)]
    return {
        "count": len(segs),
        "duration": round(segs[-1]["end"], 1),
        "cps_avg": round(sum(cps) / len(cps), 1),
        "cps_max": round(max(cps), 1),
        "chars_avg": round(sum(lengths) / len(lengths), 1),
        "chars_max": max(lengths),
        "gap_avg": round(sum(gaps) / len(gaps), 2) if gaps else 0,
        "gap_min": round(min(gaps), 2) if gaps else 0,
        "over_20_chars_per_sec": sum(1 for c in cps if c > 20),
        "over_42_chars": sum(1 for n in lengths if n > 42),
    }


def build_segments() -> list[dict]:
    segs = []
    t = 0.0
    for text in SEGMENTS:
        dur = max(1.6, len(text) / 5.3)           # 한국어 발화 속도 근사(초당 약 5.3자)
        segs.append({"start": round(t, 2), "end": round(t + dur, 2), "text": text})
        t = round(t + dur + 0.35, 2)              # 문장 사이 호흡
    return segs


def build() -> dict:
    segs = build_segments()
    with tempfile.TemporaryDirectory() as tmp:
        base = str(Path(tmp) / "demo")
        save_all(segs, base, TITLE, SOURCE, "ko")
        files = {}
        for ext in ("srt", "vtt", "md", "html"):
            files[ext] = Path(base + "." + ext).read_text(encoding="utf-8")

    html = files["html"]
    return {
        "meta": {
            "title": TITLE,
            "source": SOURCE,
            "language": "ko",
            "model": "faster-whisper small (표본 재현)",
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "formats": ["srt", "vtt", "md", "html"],
        },
        "segments": [
            {"start": s["start"], "end": s["end"], "text": s["text"],
             "start_label": ts_srt(s["start"])[:8].replace(":", ":"),
             "end_label": ts_vtt(s["end"])[:8]}
            for s in segs
        ],
        "metrics": metrics(segs),
        "formats": {
            "srt": files["srt"],
            "vtt": files["vtt"],
            "md": files["md"],
            "html_preview": html[:4000],
            "html_bytes": len(html.encode("utf-8")),
        },
        "qa_rules": [
            {"id": "cps", "label": "초당 글자 수 ≤ 20", "value": None},
            {"id": "chars", "label": "자막 한 줄 ≤ 42자", "value": None},
            {"id": "gap", "label": "자막 간격 ≥ 0.08초", "value": None},
            {"id": "monotonic", "label": "시간이 거꾸로 가지 않음", "value": None},
            {"id": "escape", "label": "HTML 특수문자 이스케이프", "value": None},
        ],
    }


def main() -> int:
    data = build()
    out = ROOT / "docs" / "data" / "demo.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    m = data["metrics"]
    print(f"demo.json 생성: {out}")
    print(f"  자막 {m['count']}개 · {m['duration']}초 · CPS 평균 {m['cps_avg']} (최대 {m['cps_max']})")
    print(f"  한 줄 최대 {m['chars_max']}자 · 간격 최소 {m['gap_min']}초")
    return 0


if __name__ == "__main__":
    sys.exit(main())
