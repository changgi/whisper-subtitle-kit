#!/usr/bin/env python3
"""quality_gate.py — whisper-subtitle-kit 품질 하네스
    python3 scripts/quality_gate.py [--quick]

G1 layout   패키지·스킬·문서 필수 파일
G2 syntax   src·scripts·tests 구문
G3 tests    pytest (포맷·QA·시각 파싱)
G4 subtitle 데모 자막을 실제로 만들어 자막 QA 통과 + 4포맷 생성 확인
G5 docs     정적 페이지 규칙 + demo.json 정합
G6 secrets  평문 키·토큰 0건
"""

from __future__ import annotations

import argparse
import json
import py_compile
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
GREEN, RED, DIM, RESET = "\033[32m", "\033[31m", "\033[2m", "\033[0m"
if not sys.stdout.isatty():
    GREEN = RED = DIM = RESET = ""


class Gate:
    def __init__(self, name, label):
        self.name, self.label, self.checks = name, label, []

    def check(self, ok, detail):
        self.checks.append((bool(ok), detail))
        return bool(ok)

    @property
    def passed(self):
        return bool(self.checks) and all(ok for ok, _ in self.checks)


def gate_layout():
    g = Gate("layout", "패키지·스킬·문서")
    for rel in ("README.md", "LICENSE", "pyproject.toml",
                "src/whisper_subtitle_kit/cli.py", "src/whisper_subtitle_kit/formats.py",
                "src/whisper_subtitle_kit/ko_asr.py", "src/whisper_subtitle_kit/ko_cli.py",
                "src/whisper_subtitle_kit/data/ko-asr-dict.json",
                "scripts/ko_asr_fix.py", "scripts/ko_dict.py",
                "scripts/subtitle_qa.py", "scripts/build_demo_data.py",
                "docs/index.html", "docs/data/demo.json", "docs/og.png", "docs/favicon.svg"):
        g.check((ROOT / rel).exists(), rel)
    skills = sorted((ROOT / "skills").glob("*/SKILL.md"))
    g.check(len(skills) >= 2, f"skills {len(skills)}개 (≥2)")
    for sk in skills:
        t = sk.read_text(encoding="utf-8")
        g.check(t.startswith("---") and "name:" in t[:300] and "description:" in t[:600],
                f"{sk.parent.name} 프런트매터")
    g.check((ROOT / ".claude-plugin" / "plugin.json").exists(), "plugin.json")
    return g


def gate_syntax():
    g = Gate("syntax", "구문")
    bad = []
    for d in ("src", "scripts", "tests"):
        for py in (ROOT / d).rglob("*.py"):
            try:
                py_compile.compile(str(py), doraise=True,
                                   cfile=str(Path(tempfile.gettempdir()) / "w.pyc"))
            except py_compile.PyCompileError as exc:
                bad.append(f"{py.relative_to(ROOT)}: {exc.msg.splitlines()[-1][:100]}")
    g.check(not bad, f"Python 구문 실패 {len(bad)}")
    for b in bad:
        g.check(False, b)
    return g


def gate_tests():
    g = Gate("tests", "pytest")
    proc = subprocess.run([sys.executable, "-m", "pytest", "tests", "-q", "--no-header"],
                          cwd=ROOT, capture_output=True, text=True)
    tail = [ln for ln in (proc.stdout or "").splitlines() if "passed" in ln or "failed" in ln]
    g.check(proc.returncode == 0, (tail[-1] if tail else "실패")[:120])
    return g


def gate_subtitle():
    g = Gate("subtitle", "자막 생성·검수 실동작")
    sys.path.insert(0, str(ROOT / "src"))
    sys.path.insert(0, str(ROOT / "scripts"))
    try:
        from build_demo_data import build
        from whisper_subtitle_kit.formats import save_all

        data = build()
        segs = [{"start": s["start"], "end": s["end"], "text": s["text"]} for s in data["segments"]]
        g.check(len(segs) >= 20, f"표본 자막 {len(segs)}개")
        g.check(data["metrics"]["cps_max"] <= 20, f"CPS 최대 {data['metrics']['cps_max']}")
        g.check(data["metrics"]["chars_max"] <= 42, f"최장 {data['metrics']['chars_max']}자")

        with tempfile.TemporaryDirectory() as tmp:
            base = str(Path(tmp) / "check")
            saved = save_all(segs, base, "검사", "src.mp4", "ko")
            g.check(len(saved) == 4, "4포맷 생성")
            srt = Path(base + ".srt")
            qa = subprocess.run([sys.executable, str(ROOT / "scripts" / "subtitle_qa.py"),
                                 str(srt), "--json", str(Path(tmp) / "qa.json")],
                                capture_output=True, text=True)
            g.check(qa.returncode == 0, "자막 QA 통과 " + (qa.stdout.strip().splitlines() or [""])[0][:80])
            g.check((Path(tmp) / "qa.json").exists(), "QA JSON 리포트")

            # 일부러 겹친 자막은 반려되어야 한다 (게이트가 진짜로 검사하는지)
            bad = [{"start": 0, "end": 4.0, "text": "겹치는 자막"}, {"start": 3.0, "end": 6.0, "text": "다음"}]
            base2 = str(Path(tmp) / "bad")
            save_all(bad, base2, "나쁨", "src", "ko")
            qa2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "subtitle_qa.py"),
                                  base2 + ".srt"], capture_output=True, text=True)
            g.check(qa2.returncode == 1, "겹침 자막은 반려")
    except Exception as exc:  # noqa: BLE001
        g.check(False, f"예외: {exc}")
    return g


def gate_docs():
    g = Gate("docs", "페이지·데이터")
    html = (ROOT / "docs" / "index.html").read_text(encoding="utf-8")
    css = (ROOT / "docs" / "assets" / "app.css").read_text(encoding="utf-8")
    g.check(len(re.findall(r"<h1[\s>]", html)) == 1, "<h1> 1개")
    g.check("<footer" in html, "<footer>")
    g.check('lang="ko"' in html[:400], 'lang="ko"')
    g.check('name="viewport"' in html, "viewport")
    g.check('rel="icon"' in html, "파비콘")
    g.check('property="og:image"' in html and "og:image:width" in html, "OG 메타")
    g.check('rel="canonical"' in html, "canonical")
    g.check("prefers-reduced-motion" in css, "reduced-motion")
    g.check("transition: all" not in css, "transition: all 없음")
    g.check("overflow-x: clip" in css, "폭 가드")
    try:
        d = json.loads((ROOT / "docs" / "data" / "demo.json").read_text(encoding="utf-8"))
        g.check(len(d["segments"]) >= 20 and set(d["formats"]) >= {"srt", "vtt", "md", "html_preview"},
                "demo.json 구성")
        g.check(d["formats"]["srt"].startswith("1\n00:00:00,000 -->"), "SRT 실제 출력")
        g.check(d["formats"]["vtt"].startswith("WEBVTT"), "VTT 헤더")
    except Exception as exc:  # noqa: BLE001
        g.check(False, f"demo.json: {exc}")
    return g


SECRETS = [
    (re.compile(r"sk-ant-(?!fake|test|your|example)[A-Za-z0-9_\-]{20,}"), "Anthropic 키"),
    (re.compile(r"\bghp_[A-Za-z0-9]{30,}"), "GitHub PAT"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "AWS 키"),
    (re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----"), "개인키"),
]


def gate_secrets():
    g = Gate("secrets", "평문 키")
    hits, n = [], 0
    for p in ROOT.rglob("*"):
        if not p.is_file() or any(x in p.parts for x in (".git", "__pycache__", ".pytest_cache")):
            continue
        if p.suffix.lower() in {".png", ".pyc", ".whl", ".zip"}:
            continue
        n += 1
        t = p.read_text(encoding="utf-8", errors="ignore")
        for pat, label in SECRETS:
            if pat.search(t):
                hits.append(f"{p.relative_to(ROOT)} — {label}")
    g.check(not hits, f"{n}개 파일 · 의심 {len(hits)}")
    for h in hits:
        g.check(False, h)
    return g


def gate_koasr():
    """한글 오인식 누적 사전 — 사전이 유효하고, 실제 자막의 오류가 0이 되는지."""
    g = Gate("koasr", "한글 오인식 사전·보정 실동작")
    sys.path.insert(0, str(ROOT / "src"))
    try:
        from whisper_subtitle_kit import ko_asr

        data, path = ko_asr.load_dict(ROOT / "src" / "whisper_subtitle_kit" / "data" / "ko-asr-dict.json")
        errors, _warn = ko_asr.validate_dict(data)
        g.check(not errors, f"사전 유효 (오류 {len(errors)}) {path.name}")
        total = len(data["rules"]) + len(data["guards"])
        g.check(total >= 90, f"사전 항목 {total}개 (규칙 {len(data['rules'])} · 보호어 {len(data['guards'])})")

        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "whisper.srt"
            src.write_text(
                "1\n00:00:00,000 --> 00:00:03,000\n"
                "데시보드를 열어 장기기업 기능을 봅니다\n\n"
                "2\n00:00:03,200 --> 00:00:06,400\n"
                "유투브에 올린 드RAG 영상과 구글크라우드를 확인합니다\n\n"
                "3\n00:00:06,600 --> 00:00:09,000\n"
                "국가 기록원 아카이부 기록물을 피클에 넣습니다\n",
                encoding="utf-8")
            out = Path(tmp) / "fixed.srt"
            proc = subprocess.run([sys.executable, str(ROOT / "scripts" / "ko_asr_fix.py"),
                                   str(src), "-o", str(out), "--suggest"],
                                  capture_output=True, text=True)
            g.check(proc.returncode == 0, "보정 실행 " + (proc.stdout.strip().splitlines() or [""])[0][:80])
            text = out.read_text(encoding="utf-8")
            for bad in ("데시보드", "장기기업", "유투브", "드RAG", "구글크라우드", "아카이부"):
                g.check(bad not in text, f"오인식 제거: {bad}")
            for good in ("대시보드", "장기 기억", "유튜브", "드래그", "구글 클라우드",
                         "국가기록원", "아카이브", "피클"):
                g.check(good in text, f"바른 표기: {good}")
            times_src = [ln for ln in src.read_text(encoding="utf-8").splitlines() if "-->" in ln]
            times_out = [ln for ln in text.splitlines() if "-->" in ln]
            g.check(times_src == times_out, "타임코드 바이트 동일")
            g.check(not out.read_bytes().startswith(b"\xef\xbb\xbf"), "BOM 없는 UTF-8")
            rep_path = Path(str(out) + ".ko-fix.json")
            g.check(rep_path.exists(), "변경 리포트 JSON")
            if rep_path.exists():
                rep = json.loads(rep_path.read_text(encoding="utf-8"))
                g.check(rep["changed_cues"] == 3 and rep["edits"] >= 6,
                        f"리포트 수치 큐 {rep['changed_cues']} · {rep['edits']}곳")
                g.check(Path(str(out) + ".ko-fix.md").exists(), "Markdown 리포트")
            qa = subprocess.run([sys.executable, str(ROOT / "scripts" / "subtitle_qa.py"), str(out)],
                                capture_output=True, text=True)
            g.check(qa.returncode == 0, "보정본 자막 QA 통과")

            # 사전 관리 CLI 가 실제로 사전을 늘리는지
            tmpdict = Path(tmp) / "d.json"
            tmpdict.write_text(json.dumps({"schema": ko_asr.SCHEMA_DICT, "rules": [], "guards": []}),
                               encoding="utf-8")
            add = subprocess.run([sys.executable, str(ROOT / "scripts" / "ko_dict.py"),
                                  "--dict", str(tmpdict), "add", "데시보드", "대시보드",
                                  "--domain", "IT"], capture_output=True, text=True)
            g.check(add.returncode == 0, "ko-dict add")
            val = subprocess.run([sys.executable, str(ROOT / "scripts" / "ko_dict.py"),
                                  "--dict", str(tmpdict), "validate"], capture_output=True, text=True)
            g.check(val.returncode == 0, "ko-dict validate")
    except Exception as exc:  # noqa: BLE001
        g.check(False, f"예외: {exc}")
    return g


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    args = ap.parse_args(argv[1:])
    gates = [gate_layout(), gate_syntax()]
    gates += [gate_docs(), gate_secrets(), gate_koasr()] if args.quick else [
        gate_tests(), gate_subtitle(), gate_koasr(), gate_docs(), gate_secrets()
    ]
    total = sum(len(g.checks) for g in gates)
    passed = sum(1 for g in gates for ok, _ in g.checks if ok)
    print("\nwhisper-subtitle-kit · quality gate")
    print("=" * 66)
    for g in gates:
        mark = f"{GREEN}PASS{RESET}" if g.passed else f"{RED}FAIL{RESET}"
        print(f"[{mark}] {g.name:<9} {g.label}  {DIM}{sum(1 for ok,_ in g.checks if ok)}/{len(g.checks)}{RESET}")
        for ok, detail in g.checks:
            if not ok:
                print(f"        {RED}✗{RESET} {detail}")
            elif g.name == "subtitle":
                print(f"        {GREEN}·{RESET} {detail}")
    print("-" * 66)
    print(f"checks {passed}/{total} · score {100.0*passed/total:.1f} · "
          f"{'OK' if all(g.passed for g in gates) else 'BLOCKED'}")
    return 0 if all(g.passed for g in gates) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
