"""ko-asr-dict 사전 관리·자막 보정 CLI.

두 개의 명령으로 설치된다.

    subtitle-fix  보정 실행 (SRT/VTT → 보정본 + 리포트)
    ko-dict       사전 관리 (add · guard · list · stats · validate · suggest · learn)

윈도우·맥 모두 같은 명령이다(pip install -e . 뒤). 설치 없이 저장소에서 바로 쓰려면
scripts/ko_asr_fix.py · scripts/ko_dict.py 를 쓰면 된다.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ko_asr
from .ko_asr import (Corrector, add_guard, add_rule, dict_search_paths, find_dict,
                     fix_caption, load_dict, render_report_md, safe_stdout,
                     set_enabled, suggest, update_hits, validate_dict)


# --------------------------------------------------------------------------
# subtitle-fix
# --------------------------------------------------------------------------

def _default_out(src: Path) -> Path:
    return src.with_name(f"{src.stem}.fixed{src.suffix}")


def fix_main(argv: list[str] | None = None) -> int:
    safe_stdout()
    ap = argparse.ArgumentParser(
        prog="subtitle-fix",
        description="한국어 Whisper 오인식 누적 사전으로 SRT/VTT 자막을 보정한다 "
                    "(타임코드 보존 · 원본 보존 · 변경 리포트)")
    ap.add_argument("input", help="보정할 .srt / .vtt 파일")
    ap.add_argument("-o", "--output", default=None,
                    help="보정본 경로 (기본: <이름>.fixed.srt)")
    ap.add_argument("--dict", default=None, help="사전 경로 (기본: 동봉 사전)")
    ap.add_argument("--report", default=None, help="변경 내역 JSON 경로 (기본: <출력>.ko-fix.json)")
    ap.add_argument("--report-md", default=None, help="사람이 읽는 Markdown 리포트 경로")
    ap.add_argument("--max-risk", choices=["low", "medium", "high"], default="high",
                    help="이 위험도까지만 적용 (기본 high = 전부)")
    ap.add_argument("--dry-run", action="store_true", help="파일을 쓰지 않고 변경만 보여준다")
    ap.add_argument("--learn-hits", action="store_true",
                    help="이번 실행에서 걸린 횟수를 사전 stats 에 누적한다")
    ap.add_argument("--suggest", action="store_true",
                    help="사전에 없는 새 오인식 후보도 함께 찾는다")
    ap.add_argument("--quiet", action="store_true", help="요약만 출력")
    args = ap.parse_args(argv)

    src = Path(args.input)
    if not src.exists():
        print(f"파일을 찾을 수 없습니다: {src}", file=sys.stderr)
        return 2
    if src.suffix.lower() not in (".srt", ".vtt"):
        print(f"지원하지 않는 확장자입니다(.srt/.vtt): {src.suffix}", file=sys.stderr)
        return 2

    try:
        data, dict_path = load_dict(args.dict)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"사전 오류: {exc}", file=sys.stderr)
        return 1

    corrector = Corrector(data, max_risk=args.max_risk)
    out = Path(args.output) if args.output else _default_out(src)

    if args.dry_run:
        blocks, info = ko_asr.parse_caption(src)
        n = changed = edits = 0
        for b in blocks:
            if b.kind != "cue":
                continue
            n += 1
            body = "\n".join(b.lines[b.text_from:])
            new, e = corrector.fix_line_with_markup(body)
            if e:
                changed += 1
                edits += len(e)
                if not args.quiet:
                    print(f"[{n}] {body}  ->  {new}")
        print(f"\n(dry-run) 자막 {n}개 · 변경 {changed}개 큐 · {edits}곳 · 사전 {dict_path}")
        return 0

    report = fix_caption(src, out, corrector)
    report["dict"] = {"path": str(dict_path), "version": data.get("version", ""),
                      "rules": len(data.get("rules", [])),
                      "guards": len(data.get("guards", [])),
                      "max_risk": args.max_risk,
                      "skipped_by_risk": corrector.skipped_by_risk}
    report["counts"] = corrector.counts()
    if args.suggest:
        report["unmatched_candidates"] = suggest(src, data)

    report_path = Path(args.report) if args.report else out.with_suffix(out.suffix + ".ko-fix.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n",
                           encoding="utf-8", newline="\n")

    md_path = Path(args.report_md) if args.report_md else out.with_suffix(out.suffix + ".ko-fix.md")
    md_path.write_text(render_report_md(report, report["dict"]), encoding="utf-8", newline="\n")

    if args.learn_hits and corrector.hits:
        update_hits(corrector.hits, dict_path)

    print(f"사전 v{data.get('version', '?')} · 규칙 {len(data.get('rules', []))} · "
          f"보호어 {len(data.get('guards', []))}")
    print(f"자막 {report['cues']}개 · 보정 {report['changed_cues']}개 큐 · {report['edits']}곳 "
          f"({report['encoding_in']}{' → BOM 제거' if report['bom_in'] else ''} → UTF-8/LF)")
    if not args.quiet:
        for c in report["changes"]:
            fixed = ", ".join(f"{e['wrong']}→{e['right']}" for e in c["edits"])
            print(f"  [{c['cue']}] {c['start']}  {fixed}")
    if args.suggest and report["unmatched_candidates"]:
        print("사전에 없는 후보:")
        for s in report["unmatched_candidates"][:10]:
            print(f"  - {s['token']} ({s['reason']}) {s['hint']}")
    print(f"출력: {out}")
    print(f"리포트: {report_path} · {md_path}")
    if report["backup"]:
        print(f"원본 백업: {report['backup']}")
    return 0


# --------------------------------------------------------------------------
# ko-dict
# --------------------------------------------------------------------------

def dict_main(argv: list[str] | None = None) -> int:
    safe_stdout()
    ap = argparse.ArgumentParser(prog="ko-dict", description="한국어 ASR 오인식 사전 관리")
    ap.add_argument("--dict", default=None, help="사전 경로 (기본: 동봉 사전)")
    sub = ap.add_subparsers(dest="cmd")

    p_add = sub.add_parser("add", help="오인식 규칙 추가/수정")
    p_add.add_argument("wrong")
    p_add.add_argument("right")
    p_add.add_argument("--domain", default="general",
                       help="AI / IT / 기록관리 / 공공 / 실무 / general")
    p_add.add_argument("--note", default="")
    p_add.add_argument("--boundary", choices=["word", "none"], default="word")
    p_add.add_argument("--risk", choices=["low", "medium", "high"], default="low")
    p_add.add_argument("--context", default="", help="쉼표로 구분한 문맥 낱말(하나 이상 있으면 적용)")

    p_g = sub.add_parser("guard", help="보호어(고유명사·기관명) 등록")
    p_g.add_argument("term")
    p_g.add_argument("--variants", default="", help="쉼표로 구분한 오인식 변형")
    p_g.add_argument("--note", default="")

    p_d = sub.add_parser("disable", help="규칙 잠시 끄기(과보정 방지)")
    p_d.add_argument("wrong")
    p_e = sub.add_parser("enable", help="규칙 다시 켜기")
    p_e.add_argument("wrong")

    p_l = sub.add_parser("list", help="사전 항목 보기")
    p_l.add_argument("--domain", default=None)
    p_l.add_argument("--json", action="store_true")

    sub.add_parser("stats", help="도메인·적중 통계")
    sub.add_parser("validate", help="사전 검사(중복·충돌·위험)")
    p_s = sub.add_parser("suggest", help="자막에서 사전에 없는 오인식 후보 찾기")
    p_s.add_argument("input")
    p_s.add_argument("--json", action="store_true")
    p_p = sub.add_parser("learn", help="보정 리포트의 적중 수를 사전에 누적")
    p_p.add_argument("report")
    sub.add_parser("path", help="지금 쓰는 사전 경로와 찾는 순서")

    args = ap.parse_args(argv)
    if not args.cmd:
        ap.print_help()
        return 0

    try:
        data, path = load_dict(args.dict)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"사전 오류: {exc}", file=sys.stderr)
        return 1

    if args.cmd == "add":
        ctx = [c.strip() for c in args.context.split(",") if c.strip()]
        p = add_rule(args.wrong, args.right, args.domain, args.note,
                     args.boundary, args.risk, ctx, path)
        print(f"규칙 추가: {args.wrong} → {args.right} ({args.domain}) · {p}")
    elif args.cmd == "guard":
        vs = [v.strip() for v in args.variants.split(",") if v.strip()]
        p = add_guard(args.term, vs, args.note, path)
        print(f"보호어 추가: {args.term} (변형 {len(vs)}개) · {p}")
    elif args.cmd in ("disable", "enable"):
        p = set_enabled(args.wrong, args.cmd == "enable", path)
        print(f"{args.cmd}: {args.wrong} · {p}")
    elif args.cmd == "list":
        rows = [r for r in data["rules"] if not args.domain or r["domain"] == args.domain]
        if args.json:
            print(json.dumps({"dict": str(path), "rules": rows,
                              "guards": data["guards"]}, ensure_ascii=False, indent=2))
        else:
            print(f"# {path}  v{data.get('version', '?')}")
            for r in rows:
                state = "" if r.get("enabled", True) else "  [off]"
                print(f"{r['wrong']}\t→ {r['right']}\t[{r['domain']}/{r['risk']}]"
                      f"\thits={r.get('hits', 0)}{state}"
                      + (f"\t{r['note']}" if r.get("note") else ""))
            print(f"\n규칙 {len(rows)}개 · 보호어 {len(data['guards'])}개")
    elif args.cmd == "stats":
        by_domain: dict[str, int] = {}
        for r in data["rules"]:
            by_domain[r["domain"]] = by_domain.get(r["domain"], 0) + 1
        print(f"사전 v{data.get('version', '?')} · {path}")
        print(f"규칙 {len(data['rules'])} · 보호어 {len(data['guards'])} · "
              f"총 {len(data['rules']) + len(data['guards'])}항목")
        for d, n in sorted(by_domain.items(), key=lambda kv: -kv[1]):
            print(f"  {d}: {n}")
        top = sorted((r for r in data["rules"] if r.get("hits")), key=lambda r: -r["hits"])[:10]
        if top:
            print("많이 걸린 규칙:")
            for r in top:
                print(f"  {r['wrong']} → {r['right']}  {r['hits']}회")
    elif args.cmd == "validate":
        errors, warnings = validate_dict(data)
        for w in warnings:
            print(f"경고: {w}")
        for e in errors:
            print(f"오류: {e}")
        if errors:
            print(f"\n반려 — 오류 {len(errors)} · 경고 {len(warnings)}")
            return 1
        print(f"통과 — 오류 0 · 경고 {len(warnings)} · "
              f"규칙 {len(data['rules'])} · 보호어 {len(data['guards'])}")
    elif args.cmd == "suggest":
        cands = suggest(args.input, data)
        if args.json:
            print(json.dumps(cands, ensure_ascii=False, indent=2))
        elif not cands:
            print("사전에 없는 후보가 없습니다.")
        else:
            print(f"후보 {len(cands)}개 — ko-dict add \"잘못\" \"바름\" --domain ... 로 추가")
            for c in cands:
                print(f"  {c['token']}\t{c['reason']}\t{c['hint']}")
    elif args.cmd == "learn":
        rep = json.loads(Path(args.report).read_text(encoding="utf-8"))
        counts = rep.get("counts") or {}
        if not counts:
            print("리포트에 counts 가 없습니다(--learn-hits 로 만든 리포트가 필요)")
            return 1
        p = update_hits(counts, path)
        print(f"적중 {len(counts)}개 규칙 누적 · {p}")
    elif args.cmd == "path":
        print(f"사용 중: {find_dict(args.dict)}")
        print("찾는 순서:")
        for i, q in enumerate(dict_search_paths(), 1):
            print(f"  {i}. {q}{'  (있음)' if q.exists() else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(fix_main())
