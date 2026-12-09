"""한국어 Whisper 오인식 누적 사전(ko-asr-dict) + 자동 보정기.

왜 필요한가
    faster-whisper 는 강의·회의 한국어에서 같은 말을 같은 방식으로 틀린다
    (`데시보드`·`드레그`·`유투브`·`장기기업`). 한 번 찾은 오인식을 사전에 적어 두면
    다음 영상에서 그 오류는 자동으로 사라지고, 새로 발견된 것만 사람이 추가하면 된다.

설계 원칙
    1) **타임코드는 건드리지 않는다** — 자막 번호·시간 줄은 문자열 그대로 옮겨 쓴다.
       보정은 큐의 본문 줄에만 들어간다. 그래서 영상과의 동기 어긋남이 0이다.
    2) **한 번만 훑는다(no cascade)** — 원본 텍스트를 왼쪽에서 오른쪽으로 한 번 읽으며
       치환하고, 치환 결과를 다시 규칙에 걸지 않는다. `A→B`, `B→C` 규칙이 있어도
       `A→C` 로 연쇄되지 않는다.
    3) **긴 패턴이 먼저** — `장기기업` 이 `기업` 보다 먼저 걸린다.
    4) **보호어(guard)는 절대 건드리지 않는다** — `피클`·`아카이브`·`국가기록원` 처럼
       고유명사·기관명은 사전의 어떤 규칙도 그 안을 고치지 못한다.
    5) **되돌릴 수 있게 남긴다** — 바꾼 곳은 전부 리포트(JSON/Markdown)에 남는다.
       원본 파일은 덮어쓰지 않는다(같은 경로를 줘도 `.bak` 를 남긴다).
    6) **인코딩을 삼키지 않는다** — UTF-8(BOM 포함)·CP949(윈도우 옛 메모장)로 읽고,
       항상 BOM 없는 UTF-8(LF)로 쓴다. R7(자막 QA)과 같은 규칙이다.

사전 파일(ko-asr-dict.json)
    {
      "schema": "ko-asr-dict/1",
      "version": "2026.12.09",
      "rules":  [{"wrong": "데시보드", "right": "대시보드", "domain": "IT",
                  "boundary": "word", "context": [], "risk": "low",
                  "note": "Whisper 가 ㅐ/ㅔ 를 흘림", "enabled": true, "hits": 0}],
      "guards": [{"term": "국가기록원", "variants": ["국가 기록원"], "note": "기관명"}]
    }

    boundary  "word"  — 앞뒤가 한글·영문·숫자면 치환하지 않는다(기본)
              "none"  — 부분 문자열도 치환(영문이 섞인 `드RAG` 같은 것)
    context   비어 있지 않으면, 그중 하나가 같은 큐 안에 있을 때만 치환(위험한 규칙용)
    risk      low | medium | high — `--max-risk low` 로 보수적 실행
    enabled   false 면 건너뛴다(`ko-dict disable`)

찾는 순서(--dict 미지정 시)
    1) 환경변수 KO_ASR_DICT
    2) 패키지 동봉 사전  src/whisper_subtitle_kit/data/ko-asr-dict.json
    3) 사용자 사전        ~/.config/whisper-subtitle-kit/ko-asr-dict.json
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone, timedelta
from pathlib import Path

SCHEMA_DICT = "ko-asr-dict/1"
SCHEMA_REPORT = "ko-asr-report/1"
KST = timezone(timedelta(hours=9))

PACKAGE_ROOT = Path(__file__).resolve().parent
BUNDLED_DICT = PACKAGE_ROOT / "data" / "ko-asr-dict.json"
USER_DICT = Path.home() / ".config" / "whisper-subtitle-kit" / "ko-asr-dict.json"

# 한글·영문·숫자 — '단어 경계' 판정에 쓰는 글자 집합
WORD_CHAR = re.compile(r"[0-9A-Za-z\uac00-\ud7a3]")
# 자막 본문에서 건드리면 안 되는 표기(<i>, <c.yellow>, {\an8}, {\pos(..)})
MARKUP = re.compile(r"(<[^>]{1,40}>|\{\\[^}]{1,40}\})")
TIMING = re.compile(
    r"^\s*(-?\d{1,3}):(\d{2}):(\d{2})[,.．](\d{1,3})\s*-->\s*"
    r"(-?\d{1,3}):(\d{2}):(\d{2})[,.．](\d{1,3})(.*)$"
)


def now_kst() -> str:
    return datetime.now(KST).strftime("%Y-%m-%dT%H:%M:%S+09:00")


# --------------------------------------------------------------------------
# 사전 입출력
# --------------------------------------------------------------------------

def dict_search_paths() -> list[Path]:
    paths = []
    env = os.environ.get("KO_ASR_DICT")
    if env:
        paths.append(Path(env).expanduser())
    paths += [BUNDLED_DICT, USER_DICT]
    return paths


def find_dict(explicit: str | Path | None = None) -> Path:
    """사전 파일 경로를 정한다. 없으면 동봉 사전을 사용자 사전으로 복사해 만든다."""
    if explicit:
        p = Path(explicit).expanduser()
        if not p.exists():
            raise FileNotFoundError(f"사전 파일을 찾을 수 없습니다: {p}")
        return p
    for p in dict_search_paths():
        if p.exists():
            return p
    # 아무 데도 없으면 동봉 사전을 사용자 위치로 복사
    if BUNDLED_DICT.exists():
        USER_DICT.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(BUNDLED_DICT, USER_DICT)
        return USER_DICT
    raise FileNotFoundError("ko-asr-dict.json 을 찾을 수 없습니다 (--dict 로 지정하세요)")


def load_dict(path: str | Path | None = None) -> tuple[dict, Path]:
    path = find_dict(path)
    raw = path.read_bytes()
    if raw.startswith(b"\xef\xbb\xbf"):
        raw = raw[3:]
    data = json.loads(raw.decode("utf-8"))
    data.setdefault("schema", SCHEMA_DICT)
    data.setdefault("rules", [])
    data.setdefault("guards", [])
    for r in data["rules"]:
        r.setdefault("domain", "general")
        r.setdefault("boundary", "word")
        r.setdefault("context", [])
        r.setdefault("risk", "low")
        r.setdefault("note", "")
        r.setdefault("enabled", True)
        r.setdefault("hits", 0)
    for g in data["guards"]:
        g.setdefault("variants", [])
        g.setdefault("note", "")
        g.setdefault("enabled", True)
        g.setdefault("hits", 0)
    return data, path


def save_dict(data: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data["updated"] = now_kst()
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def validate_dict(data: dict) -> tuple[list[str], list[str]]:
    """사전 자체 검사. (치명 오류, 경고) 를 돌려준다."""
    errors: list[str] = []
    warnings: list[str] = []
    if data.get("schema") != SCHEMA_DICT:
        errors.append(f"schema 가 {SCHEMA_DICT} 가 아닙니다: {data.get('schema')!r}")

    seen: dict[str, dict] = {}
    for i, r in enumerate(data.get("rules", [])):
        wrong, right = str(r.get("wrong", "")), str(r.get("right", ""))
        if not wrong or not right:
            errors.append(f"rules[{i}] wrong/right 가 비었습니다")
            continue
        if wrong == right:
            errors.append(f"rules[{i}] '{wrong}' — wrong 과 right 가 같습니다(보호어는 guards 로)")
        if wrong in seen and seen[wrong].get("right") != right:
            errors.append(f"'{wrong}' 이 서로 다른 값으로 중복 정의됨: "
                          f"{seen[wrong].get('right')!r} vs {right!r}")
        seen[wrong] = r
        if r.get("boundary") not in ("word", "none"):
            errors.append(f"rules[{i}] '{wrong}' boundary 값이 word/none 이 아닙니다")
        if r.get("risk") not in ("low", "medium", "high"):
            errors.append(f"rules[{i}] '{wrong}' risk 값이 low/medium/high 가 아닙니다")
        if r.get("boundary", "word") == "word" and not WORD_CHAR.search(wrong):
            warnings.append(f"rules[{i}] '{wrong}' 는 단어 경계 규칙인데 글자가 없습니다")
        if len(wrong) == 1:
            warnings.append(f"rules[{i}] '{wrong}' 는 1글자 규칙입니다 — 과보정 위험")
        if right in seen and seen[right].get("wrong") != right:
            warnings.append(f"'{right}' 는 다른 규칙의 결과이기도 합니다(연쇄는 없음)")

    for j, g in enumerate(data.get("guards", [])):
        if not g.get("term"):
            errors.append(f"guards[{j}] term 이 비었습니다")
        for v in g.get("variants", []):
            if v == g.get("term"):
                warnings.append(f"guards[{j}] '{v}' 는 보호어 자신입니다 — 규칙으로 옮기세요")
            if v in seen and seen[v].get("right") != g.get("term"):
                errors.append(f"보호어 변형 '{v}' 가 규칙의 wrong 과 충돌합니다")
    return errors, warnings


# --------------------------------------------------------------------------
# 보정기
# --------------------------------------------------------------------------

@dataclass
class _Matcher:
    wrong: str
    right: str
    boundary: str
    context: list[str]
    risk: str
    domain: str
    note: str
    kind: str          # rule | guard
    key: str           # stats 를 붙일 키(wrong 원문)


@dataclass
class Edit:
    wrong: str
    right: str
    domain: str
    kind: str
    start: int          # 큐 본문 안의 위치(문자 단위)

    def as_dict(self) -> dict:
        return {"wrong": self.wrong, "right": self.right,
                "domain": self.domain, "kind": self.kind}


@dataclass
class CueResult:
    index: str
    start: str
    end: str
    before: str
    after: str
    edits: list[Edit] = field(default_factory=list)

    @property
    def changed(self) -> bool:
        return bool(self.edits)


class Corrector:
    """한국어 ASR 오인식 보정기. 사전 하나로 텍스트·자막 파일을 고친다."""

    def __init__(self, data: dict, max_risk: str = "high"):
        order = {"low": 0, "medium": 1, "high": 2}
        limit = order.get(max_risk, 2)
        self.matchers: list[_Matcher] = []
        self.protect: list[str] = []
        self.dict_data = data
        self.hits: dict[str, int] = {}
        self.skipped_by_risk = 0

        for r in data.get("rules", []):
            if not r.get("enabled", True):
                continue
            if order.get(r.get("risk", "low"), 0) > limit:
                self.skipped_by_risk += 1
                continue
            self.matchers.append(_Matcher(
                wrong=str(r["wrong"]), right=str(r["right"]),
                boundary=r.get("boundary", "word"), context=list(r.get("context") or []),
                risk=r.get("risk", "low"), domain=r.get("domain", "general"),
                note=r.get("note", ""), kind="rule", key=str(r["wrong"])))

        for g in data.get("guards", []):
            if not g.get("enabled", True):
                continue
            term = str(g["term"])
            self.protect.append(term)
            for v in g.get("variants", []):
                self.matchers.append(_Matcher(
                    wrong=str(v), right=term, boundary="word",
                    context=[], risk="low", domain="guard",
                    note=g.get("note", ""), kind="guard", key=str(v)))

        # 긴 패턴 먼저, 같은 길이면 사전 순서 유지
        self.matchers.sort(key=lambda m: len(m.wrong), reverse=True)
        self.protect.sort(key=len, reverse=True)

    # -- 저수준 ---------------------------------------------------------
    def _probe(self, text: str) -> list[_Matcher]:
        """원본에서 보호어가 차지하는 구간을 찾는다."""
        spans = []
        for term in self.protect:
            start = 0
            while True:
                i = text.find(term, start)
                if i < 0:
                    break
                spans.append((i, i + len(term)))
                start = i + 1
        return spans

    @staticmethod
    def _inside(spans: list[tuple[int, int]], a: int, b: int) -> bool:
        return any(a < y and x < b for x, y in spans)

    @staticmethod
    def _boundary_ok(text: str, i: int, n: int, kind: str) -> bool:
        """단어 경계 판정.

        한국어는 조사가 붙어 `데시보드를`처럼 이어진다. 그래서 **앞 경계만 본다**
        (앞 글자가 한글·영문·숫자면 더 긴 낱말의 일부로 보고 건드리지 않는다).
        뒤 글자는 한글이면 조사일 수 있으므로 허용하되, 영문·숫자면 같은
        영문 토큰의 일부(`APIx`)로 보고 막는다.
        """
        if kind == "none":
            return True
        before = text[i - 1] if i > 0 else ""
        after = text[i + n] if i + n < len(text) else ""
        if before and WORD_CHAR.match(before):
            return False
        if after and re.match(r"[0-9A-Za-z]", after):
            return False
        return True

    def fix(self, text: str) -> tuple[str, list[Edit]]:
        """한 줄(또는 한 큐 본문)을 보정한다. (새 텍스트, 변경 목록)"""
        if not text:
            return text, []
        protected = self._probe(text)
        out: list[str] = []
        edits: list[Edit] = []
        i, n = 0, len(text)
        while i < n:
            hit = None
            for m in self.matchers:
                w = len(m.wrong)
                if i + w > n:
                    continue
                if text[i:i + w].lower() != m.wrong.lower():
                    continue
                if not self._boundary_ok(text, i, w, m.boundary):
                    continue
                if m.context and not any(c in text for c in m.context):
                    continue
                if self._inside(protected, i, i + w):
                    continue
                hit = m
                break
            if hit is None:
                out.append(text[i])
                i += 1
                continue
            out.append(hit.right)
            edits.append(Edit(hit.wrong, hit.right, hit.domain, hit.kind, i))
            self.hits[hit.key] = self.hits.get(hit.key, 0) + 1
            i += len(hit.wrong)
        return "".join(out), edits

    def fix_line_with_markup(self, line: str) -> tuple[str, list[Edit]]:
        """<i>·{\\an8} 같은 태그는 그대로 두고 그 사이 글자만 보정한다."""
        if not line:
            return line, []
        parts = MARKUP.split(line)
        edits: list[Edit] = []
        for idx, part in enumerate(parts):
            if idx % 2:            # 태그 조각
                continue
            if not part:
                continue
            parts[idx], e = self.fix(part)
            edits.extend(e)
        return "".join(parts), edits

    def counts(self) -> dict[str, int]:
        return dict(sorted(self.hits.items(), key=lambda kv: (-kv[1], kv[0])))


# --------------------------------------------------------------------------
# 자막 파일(SRT/VTT) — 타임코드 보존 파서
# --------------------------------------------------------------------------

@dataclass
class Block:
    kind: str                   # cue | raw
    lines: list[str]
    header_index: int = -1      # 큐 번호/ID 줄 위치
    timing_index: int = -1      # 시간 줄 위치
    text_from: int = -1         # 본문 시작 줄


def _decode(raw: bytes) -> tuple[str, str, bool]:
    """(텍스트, 인코딩 이름, BOM 여부)"""
    bom = raw.startswith(b"\xef\xbb\xbf")
    if bom:
        return raw[3:].decode("utf-8"), "utf-8", True
    try:
        return raw.decode("utf-8"), "utf-8", False
    except UnicodeDecodeError:
        # 윈도우 옛 메모장·한글 엑셀에서 나온 CP949 자막
        return raw.decode("cp949"), "cp949", False


def parse_caption(path: str | Path) -> tuple[list[Block], dict]:
    path = Path(path)
    raw = path.read_bytes()
    text, enc, bom = _decode(raw)
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and lines[-1] == "":
        lines.pop()

    blocks: list[Block] = []
    chunk: list[str] = []
    for line in lines + [""]:
        if line.strip() == "":
            if chunk:
                blocks.append(_classify(chunk))
                chunk = []
            continue
        chunk.append(line)
    info = {"encoding": enc, "bom": bom, "is_vtt": path.suffix.lower() == ".vtt"
            or (lines and lines[0].strip().upper().startswith("WEBVTT"))}
    return blocks, info


def _classify(chunk: list[str]) -> Block:
    first = chunk[0].strip()
    upper = first.upper()
    if upper.startswith(("NOTE", "STYLE", "REGION")) or upper == "WEBVTT" \
            or upper.startswith("WEBVTT "):
        return Block("raw", chunk)
    for i, line in enumerate(chunk[:3]):
        if TIMING.match(line):
            has_id = i > 0
            return Block("cue", chunk, header_index=0 if has_id else -1,
                         timing_index=i, text_from=i + 1)
    return Block("raw", chunk)


def _timing_parts(timing: str) -> tuple[str, str, str]:
    m = TIMING.match(timing)
    if not m:
        return "", "", ""
    start = f"{m.group(1)}:{m.group(2)}:{m.group(3)},{m.group(4)}"
    end = f"{m.group(5)}:{m.group(6)}:{m.group(7)},{m.group(8)}"
    return start, end, timing


def fix_caption(caption_path: str | Path, out_path: str | Path, corrector: Corrector,
                make_backup: bool = True) -> dict:
    """자막 파일을 보정해 새 파일로 쓴다. 타임코드는 바이트 그대로 유지된다."""
    caption_path, out_path = Path(caption_path), Path(out_path)
    blocks, info = parse_caption(caption_path)
    results: list[CueResult] = []
    n_cues = 0

    for block in blocks:
        if block.kind != "cue":
            continue
        n_cues += 1
        timing = block.lines[block.timing_index]
        start, end, _ = _timing_parts(timing)
        index = block.lines[block.header_index].strip() if block.header_index >= 0 \
            else str(n_cues)
        before_lines = block.lines[block.text_from:]
        after_lines, edits = [], []
        for line in before_lines:
            new, e = corrector.fix_line_with_markup(line)
            after_lines.append(new)
            edits.extend(e)
        if edits:
            block.lines = (block.lines[:block.text_from] + after_lines)
            results.append(CueResult(index, start, end, "\n".join(before_lines),
                                     "\n".join(after_lines), edits))

    # 원본 보존: 같은 경로면 .bak 을 남긴다
    backup = None
    if make_backup and caption_path.resolve() == out_path.resolve():
        backup = caption_path.with_suffix(caption_path.suffix + ".bak")
        shutil.copyfile(caption_path, backup)

    body = "\n\n".join("\n".join(b.lines) for b in blocks)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(body + "\n", encoding="utf-8", newline="\n")

    return {
        "schema": SCHEMA_REPORT,
        "generated": now_kst(),
        "source": str(caption_path),
        "output": str(out_path),
        "backup": str(backup) if backup else None,
        "encoding_in": info["encoding"],
        "bom_in": info["bom"],
        "encoding_out": "utf-8 (no BOM, LF)",
        "is_vtt": info["is_vtt"],
        "cues": n_cues,
        "changed_cues": len(results),
        "edits": sum(len(r.edits) for r in results),
        "changes": [
            {"cue": r.index, "start": r.start, "end": r.end,
             "before": r.before, "after": r.after,
             "edits": [e.as_dict() for e in r.edits]}
            for r in results
        ],
    }


def _count(value) -> int:
    if isinstance(value, (list, tuple, set, dict)):
        return len(value)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def render_report_md(report: dict, dict_meta: dict | None = None) -> str:
    lines = ["# 한국어 자막 오인식 보정 리포트", ""]
    lines.append(f"- 원본: `{report['source']}`")
    lines.append(f"- 결과: `{report['output']}`")
    lines.append(f"- 인코딩: {report['encoding_in']}"
                 f"{' (BOM 제거)' if report.get('bom_in') else ''} → {report['encoding_out']}")
    if dict_meta:
        rules = _count(dict_meta.get("rules", 0))
        guards = _count(dict_meta.get("guards", 0))
        lines.append(f"- 사전: v{dict_meta.get('version', '?')} · 규칙 {rules} · 보호어 {guards}")
    lines.append(f"- 자막 {report['cues']}개 중 **{report['changed_cues']}개** 큐, "
                 f"**{report['edits']}곳** 보정")
    lines.append("")
    if not report["changes"]:
        lines.append("고칠 것이 없습니다. (사전에 없는 오류는 `ko-dict suggest` 로 찾아 추가)")
        return "\n".join(lines) + "\n"
    lines += ["| # | 시작 | 전 | 후 | 고친 곳 |", "|---|---|---|---|---|"]
    for c in report["changes"]:
        fixed = ", ".join(f"{e['wrong']}→{e['right']}" for e in c["edits"])
        before = c["before"].replace("\n", " / ")
        after = c["after"].replace("\n", " / ")
        lines.append(f"| {c['cue']} | {c['start']} | {before} | {after} | {fixed} |")
    lines += ["", "## 사전에 남길 후보", "",
              "리포트에서 `unmatched_candidates` 가 비어 있지 않다면 그 낱말이 다음 오인식입니다:",
              "`ko-dict add \"잘못\" \"바름\" --domain IT --note \"어디서 났는지\"`", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# 사전 관리(누적 학습) — ko-dict
# --------------------------------------------------------------------------

def add_rule(wrong: str, right: str, domain: str = "general", note: str = "",
             boundary: str = "word", risk: str = "low", context: list[str] | None = None,
             path: str | Path | None = None) -> Path:
    data, p = load_dict(path)
    if wrong == right:
        raise ValueError("wrong 과 right 가 같습니다 — 보호어라면 ko-dict guard 를 쓰세요")
    for r in data["rules"]:
        if r["wrong"] == wrong:
            r["right"], r["domain"] = right, domain
            r["note"] = note or r.get("note", "")
            r["enabled"] = True
            return save_dict(data, p)
    data["rules"].append({
        "wrong": wrong, "right": right, "domain": domain, "boundary": boundary,
        "context": context or [], "risk": risk, "note": note,
        "enabled": True, "hits": 0, "added": now_kst()[:10],
    })
    return save_dict(data, p)


def add_guard(term: str, variants: list[str] | None = None, note: str = "",
              path: str | Path | None = None) -> Path:
    data, p = load_dict(path)
    for g in data["guards"]:
        if g["term"] == term:
            g["variants"] = sorted(set(g.get("variants", [])) | set(variants or []))
            g["note"] = note or g.get("note", "")
            g["enabled"] = True
            return save_dict(data, p)
    data["guards"].append({"term": term, "variants": sorted(set(variants or [])),
                           "note": note, "enabled": True, "hits": 0})
    return save_dict(data, p)


def set_enabled(wrong: str, enabled: bool, path: str | Path | None = None) -> Path:
    data, p = load_dict(path)
    found = False
    for r in data["rules"]:
        if r["wrong"] == wrong:
            r["enabled"], found = enabled, True
    for g in data["guards"]:
        if g["term"] == wrong:
            g["enabled"], found = enabled, True
    if not found:
        raise KeyError(f"사전에 없는 항목입니다: {wrong}")
    return save_dict(data, p)


def update_hits(hits: dict[str, int], path: str | Path | None = None) -> Path:
    data, p = load_dict(path)
    for r in data["rules"]:
        if r["wrong"] in hits:
            r["hits"] = int(r.get("hits", 0)) + hits[r["wrong"]]
    for g in data["guards"]:
        for v in g.get("variants", []):
            if v in hits:
                g["hits"] = int(g.get("hits", 0)) + hits[v]
    return save_dict(data, p)


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if len(a) < len(b):
        a, b = b, a
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


MIXED = re.compile(r"([\uac00-\ud7a3]+[A-Za-z]+|[A-Za-z]+[\uac00-\ud7a3]+)")
TOKEN = re.compile(r"[\uac00-\ud7a3]{2,}")
# 조사는 낱말에 붙어 나온다 — 근사 비교 전에 떼어 본다
PARTICLES = ("에서", "에게", "에는", "에도", "으로", "부터", "까지", "보다",
             "처럼", "라고", "라는", "이며", "이고", "입니다", "이다", "이랑",
             "은", "는", "이", "가", "을", "를", "의", "에", "도", "와", "과",
             "로", "만", "며", "고", "서",
             )


def _strip_particle(tok: str) -> str:
    for p in PARTICLES:
        if tok.endswith(p) and len(tok) - len(p) >= 2:
            return tok[: -len(p)]
    return tok


def suggest(text_or_path: str | Path, data: dict, limit: int = 200) -> list[dict]:
    """사전에 없는 '오인식일 것 같은' 낱말을 찾아 준다.

    두 가지 신호만 쓴다.
      mixed  — 한글과 영문이 한 낱말에 섞임(드RAG). Whisper 가 영어 토큰으로 튄 자리.
      near   — 사전의 바른 표기와 한 글자 차이(데시보드↔대시보드).
    """
    path = Path(str(text_or_path))
    if path.exists():
        blocks, _ = parse_caption(path)
        text = "\n".join("\n".join(b.lines) for b in blocks if b.kind == "cue")
    else:
        text = str(text_or_path)

    known_wrong = {r["wrong"].lower() for r in data.get("rules", [])}
    canon = sorted({r["right"] for r in data.get("rules", [])}
                   | {g["term"] for g in data.get("guards", [])})
    found: dict[str, dict] = {}

    for m in MIXED.finditer(text):
        tok = m.group(0)
        if tok.lower() in known_wrong or any(tok in c for c in canon):
            continue
        found.setdefault(tok, {"token": tok, "reason": "mixed",
                               "hint": "한글+영문 혼용 — 한국어 표기로 바꿀 후보",
                               "nearest": "", "distance": 0})
    for m in TOKEN.finditer(text):
        raw = m.group(0)
        tok = _strip_particle(raw)
        if tok in canon or tok.lower() in known_wrong:
            continue
        best, dist = "", 99
        for c in canon:
            if " " in c or abs(len(c) - len(tok)) > 1:
                continue
            d = _levenshtein(tok, c)
            if d < dist:
                best, dist = c, d
        if best and dist == 1 and len(tok) >= 3:
            found.setdefault(tok, {"token": raw, "reason": "near",
                                   "hint": f"사전 표기 '{best}' 와 한 글자 차이",
                                   "nearest": best, "distance": dist})
    out = list(found.values())
    out.sort(key=lambda d: (d["reason"] != "mixed", d["token"]))
    return out[:limit]


# --------------------------------------------------------------------------
# 콘솔 안전 출력 (윈도우 CP949 콘솔에서 '→' 때문에 죽지 않게)
# --------------------------------------------------------------------------

def safe_stdout() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")   # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass
