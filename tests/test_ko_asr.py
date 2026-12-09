"""한국어 오인식 누적 사전(ko-asr-dict) + 자막 보정기 테스트.

지키려는 것
  1) 타임코드·자막 번호는 바이트 그대로 — 보정이 영상 동기를 흔들지 않는다
  2) 사전 예시(드RAG·장기기업·데시보드·구글크라우드)가 실제로 고쳐진다
  3) 보호어(피클·국가기록원·아카이브)는 어떤 규칙도 건드리지 않는다
  4) 한 번만 훑는다 — A→B, B→C 규칙이 있어도 A→C 로 연쇄하지 않는다
  5) UTF-8(BOM)·CP949·CRLF 를 읽고, 항상 UTF-8/LF 로 쓴다(한글 깨짐 0)
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from whisper_subtitle_kit import ko_asr  # noqa: E402
from whisper_subtitle_kit.ko_asr import Corrector, fix_caption, load_dict  # noqa: E402

FIX_CLI = ROOT / "scripts" / "ko_asr_fix.py"
DICT_CLI = ROOT / "scripts" / "ko_dict.py"


# ---------------------------------------------------------------- helpers
def srt(cues, newline="\n", bom=False, encoding="utf-8"):
    def ts(t):
        ms = int(round(t * 1000))
        h, ms = divmod(ms, 3_600_000)
        m, ms = divmod(ms, 60_000)
        s, ms = divmod(ms, 1000)
        return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"

    body = newline.join(
        f"{i}{newline}{ts(a)} --> {ts(b)}{newline}{text}{newline}"
        for i, (a, b, text) in enumerate(cues, start=1))
    data = body.encode(encoding)
    return (b"\xef\xbb\xbf" + data) if bom else data


def write(tmp_path, cues, name="a.srt", **kw):
    p = tmp_path / name
    p.write_bytes(srt(cues, **kw))
    return p


def corrector(tmp_path, rules, guards=None, max_risk="high"):
    d = {"schema": ko_asr.SCHEMA_DICT, "version": "test", "rules": rules,
         "guards": guards or []}
    p = tmp_path / "d.json"
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    data, _ = load_dict(p)
    return Corrector(data, max_risk=max_risk)


def rule(wrong, right, **kw):
    base = {"wrong": wrong, "right": right, "domain": kw.get("domain", "IT"),
            "boundary": kw.get("boundary", "word"), "context": kw.get("context", []),
            "risk": kw.get("risk", "low"), "note": "", "enabled": True, "hits": 0}
    return base


# ---------------------------------------------------------------- 사전 자체
def test_bundled_dict_is_valid_and_large_enough():
    data, path = load_dict(None)
    errors, _ = ko_asr.validate_dict(data)
    assert errors == []
    total = len(data["rules"]) + len(data["guards"])
    assert total >= 90, f"초기 사전 항목 {total}개 — 90개 이상이어야 한다"
    assert path.name == "ko-asr-dict.json"


def test_brief_examples_are_in_dictionary():
    data, _ = load_dict(None)
    mapping = {r["wrong"]: r["right"] for r in data["rules"]}
    assert mapping["드RAG"] == "드래그"
    assert mapping["장기기업"] == "장기 기억"
    assert mapping["데시보드"] == "대시보드"
    assert mapping["구글크라우드"] == "구글 클라우드"
    terms = {g["term"] for g in data["guards"]}
    assert {"피클", "국가기록원", "아카이브"} <= terms


def test_validate_catches_conflicts(tmp_path):
    d = {"schema": ko_asr.SCHEMA_DICT, "rules": [
        rule("데시", "대시"), rule("데시", "대쉬"), rule("같음", "같음")],
        "guards": [{"term": "피클", "variants": ["데시"]}]}
    errors, warnings = ko_asr.validate_dict(d)
    assert any("중복" in e for e in errors)
    assert any("같습니다" in e for e in errors)
    assert any("충돌" in e for e in errors)


# ---------------------------------------------------------------- 보정 규칙
def test_corrects_whisper_mistakes(tmp_path):
    c = corrector(tmp_path, [rule("데시보드", "대시보드"), rule("드RAG", "드래그", boundary="none"),
                             rule("구글크라우드", "구글 클라우드")])
    text, edits = c.fix("데시보드를 열고 드RAG 해서 구글크라우드에 올립니다")
    assert text == "대시보드를 열고 드래그 해서 구글 클라우드에 올립니다"
    assert len(edits) == 3


def test_word_boundary_blocks_longer_word_start(tmp_path):
    c = corrector(tmp_path, [rule("데시", "대시")])
    assert c.fix("안데시")[0] == "안데시"          # 더 긴 낱말 안(앞 글자가 한글)은 건드리지 않는다
    assert c.fix("데시 화면")[0] == "대시 화면"     # 독립 낱말이면 고친다
    assert c.fix("데시보드를")[0] == "대시보드를"  # 뒤에 조사가 붙은 것은 고친다(한국어)
    assert c.fix("APIx")[0] == "APIx"              # 영문 토큰 안은 건드리지 않는다


def test_no_cascade(tmp_path):
    c = corrector(tmp_path, [rule("가나", "다라"), rule("다라", "마바")])
    assert c.fix("가나")[0] == "다라"               # 결과를 다시 규칙에 걸지 않는다


def test_longest_pattern_wins(tmp_path):
    c = corrector(tmp_path, [rule("챗GPT", "X", boundary="none"),
                             rule("챗 지피티", "챗GPT", boundary="none")])
    assert c.fix("챗 지피티")[0] == "챗GPT"


def test_guard_is_protected(tmp_path):
    c = corrector(tmp_path, [rule("기록원", "기록관"), rule("아카", "아카이브")],
                  guards=[{"term": "국가기록원", "variants": []},
                          {"term": "아카이브", "variants": []}])
    assert c.fix("국가기록원 아카이브")[0] == "국가기록원 아카이브"


def test_guard_variant_is_corrected(tmp_path):
    c = corrector(tmp_path, [], guards=[{"term": "국가기록원",
                                         "variants": ["국가 기록원", "국립 기록원"]}])
    assert c.fix("국가 기록원에서 일합니다")[0] == "국가기록원에서 일합니다"


def test_context_gate(tmp_path):
    c = corrector(tmp_path, [rule("기업", "기억", context=["장기"])])
    assert c.fix("장기 기업")[0] == "장기 기억"
    assert c.fix("중소 기업")[0] == "중소 기업"


def test_risk_filter(tmp_path):
    c = corrector(tmp_path, [rule("쿠다", "CUDA", risk="medium"),
                             rule("드레그", "드래그", risk="low")], max_risk="low")
    assert c.fix("쿠다 드레그")[0] == "쿠다 드래그"
    assert c.skipped_by_risk == 1


def test_markup_preserved(tmp_path):
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    out, edits = c.fix_line_with_markup("<i>데시보드</i> {\\an8}확인")
    assert out == "<i>대시보드</i> {\\an8}확인"
    assert len(edits) == 1


def test_empty_and_plain_text(tmp_path):
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    assert c.fix("") == ("", [])
    assert c.fix("고칠 것이 없습니다")[0] == "고칠 것이 없습니다"


# ---------------------------------------------------------------- 파일 보정
def test_timecodes_are_byte_identical(tmp_path):
    cues = [(0, 2.5, "데시보드를 봅니다"), (3.0, 6.2, "드레그 해서 옮깁니다")]
    src = write(tmp_path, cues)
    c = corrector(tmp_path, [rule("데시보드", "대시보드"), rule("드레그", "드래그")])
    out = tmp_path / "fixed.srt"
    rep = fix_caption(src, out, c)

    before = src.read_text(encoding="utf-8").splitlines()
    after = out.read_text(encoding="utf-8").splitlines()
    times_b = [ln for ln in before if "-->" in ln]
    times_a = [ln for ln in after if "-->" in ln]
    assert times_b == times_a
    assert "-->" in out.read_text(encoding="utf-8")
    assert "대시보드를 봅니다" in out.read_text(encoding="utf-8")
    assert rep["changed_cues"] == 2 and rep["edits"] == 2


def test_vtt_keeps_header_and_ids(tmp_path):
    src = tmp_path / "a.vtt"
    src.write_text("WEBVTT\n\nNOTE 메모\n\n1\n00:00:00.000 --> 00:00:02.000\n데시보드\n\n"
                   "2\n00:00:02.000 --> 00:00:04.000 align:start\n드레그\n", encoding="utf-8")
    c = corrector(tmp_path, [rule("데시보드", "대시보드"), rule("드레그", "드래그")])
    out = tmp_path / "fixed.vtt"
    fix_caption(src, out, c)
    text = out.read_text(encoding="utf-8")
    assert text.startswith("WEBVTT")
    assert "NOTE 메모" in text
    assert "align:start" in text
    assert "대시보드" in text and "드래그" in text


def test_bom_is_stripped(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드")], bom=True)
    assert src.read_bytes().startswith(b"\xef\xbb\xbf")
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    out = tmp_path / "fixed.srt"
    rep = fix_caption(src, out, c)
    assert not out.read_bytes().startswith(b"\xef\xbb\xbf")
    assert rep["bom_in"] is True


def test_cp949_is_read_and_written_utf8(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드 확인")], encoding="cp949")
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    out = tmp_path / "fixed.srt"
    rep = fix_caption(src, out, c)
    assert rep["encoding_in"] == "cp949"
    assert "대시보드 확인" in out.read_text(encoding="utf-8")


def test_crlf_input_becomes_lf(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드")], newline="\r\n")
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    out = tmp_path / "fixed.srt"
    fix_caption(src, out, c)
    raw = out.read_bytes()
    assert b"\r\n" not in raw and b"\\r" not in raw
    assert "대시보드" in raw.decode("utf-8")


def test_same_path_keeps_backup(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드")])
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    rep = fix_caption(src, src, c)
    bak = Path(rep["backup"])
    assert bak.exists() and "데시보드" in bak.read_text(encoding="utf-8")
    assert "대시보드" in src.read_text(encoding="utf-8")


def test_report_markdown(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드")])
    c = corrector(tmp_path, [rule("데시보드", "대시보드")])
    rep = fix_caption(src, tmp_path / "o.srt", c)
    md = ko_asr.render_report_md(rep, {"version": "test", "rules": 1, "guards": 2})
    assert "데시보드→대시보드" in md
    assert "규칙 1 · 보호어 2" in md
    # 사전 객체를 통째로 넘겨도 목록을 그대로 찍지 않는다(개수만)
    md2 = ko_asr.render_report_md(rep, {"version": "t", "rules": [1, 2, 3], "guards": []})
    assert "규칙 3" in md2 and "wrong" not in md2


# ---------------------------------------------------------------- CLI
def run(args):
    return subprocess.run([sys.executable, *map(str, args)], capture_output=True, text=True)


def test_cli_end_to_end_and_qa_passes(tmp_path):
    src = write(tmp_path, [
        (0.0, 3.0, "데시보드를 열어 장기기업 기능을 확인합니다"),
        (3.2, 6.5, "유투브에 올린 드RAG 영상도 같이 봅니다"),
    ])
    out = tmp_path / "fixed.srt"
    r = run([FIX_CLI, src, "-o", out, "--suggest"])
    assert r.returncode == 0, r.stdout + r.stderr
    text = out.read_text(encoding="utf-8")
    assert "대시보드" in text and "장기 기억" in text and "유튜브" in text and "드래그" in text
    rep = json.loads((tmp_path / "fixed.srt.ko-fix.json").read_text(encoding="utf-8"))
    assert rep["changed_cues"] == 2 and rep["edits"] == 4
    assert rep["dict"]["rules"] >= 60

    qa = run([ROOT / "scripts" / "subtitle_qa.py", out])
    assert qa.returncode == 0, qa.stdout


def test_cli_dry_run_writes_nothing(tmp_path):
    src = write(tmp_path, [(0, 2, "데시보드")])
    r = run([FIX_CLI, src, "--dry-run"])
    assert r.returncode == 0
    assert "대시보드" in r.stdout
    assert not (tmp_path / "a.fixed.srt").exists()


def test_cli_rejects_unknown_extension(tmp_path):
    p = tmp_path / "a.txt"
    p.write_text("데시보드", encoding="utf-8")
    assert run([FIX_CLI, p]).returncode == 2


def test_dict_cli_add_disable_and_apply(tmp_path):
    d = tmp_path / "d.json"
    d.write_text(json.dumps({"schema": ko_asr.SCHEMA_DICT, "rules": [], "guards": []},
                            ensure_ascii=False), encoding="utf-8")
    r = run([DICT_CLI, "--dict", d, "add", "데시보드", "대시보드", "--domain", "IT"])
    assert r.returncode == 0, r.stdout + r.stderr
    r = run([DICT_CLI, "--dict", d, "add", "유투브", "유튜브"])
    assert r.returncode == 0

    src = write(tmp_path, [(0, 2, "데시보드 유투브")])
    out = tmp_path / "o.srt"
    assert run([FIX_CLI, src, "-o", out, "--dict", d]).returncode == 0
    assert out.read_text(encoding="utf-8").strip().endswith("대시보드 유튜브")

    assert run([DICT_CLI, "--dict", d, "disable", "유투브"]).returncode == 0
    out2 = tmp_path / "o2.srt"
    assert run([FIX_CLI, src, "-o", out2, "--dict", d]).returncode == 0
    assert "유투브" in out2.read_text(encoding="utf-8")

    r = run([DICT_CLI, "--dict", d, "validate"])
    assert r.returncode == 0, r.stdout


def test_dict_cli_guard_and_learn(tmp_path):
    d = tmp_path / "d.json"
    d.write_text(json.dumps({"schema": ko_asr.SCHEMA_DICT, "rules": [
        rule("데시보드", "대시보드")], "guards": []}, ensure_ascii=False), encoding="utf-8")
    assert run([DICT_CLI, "--dict", d, "guard", "국가기록원",
                "--variants", "국가 기록원"]).returncode == 0
    src = write(tmp_path, [(0, 2, "데시보드 국가 기록원")])
    out = tmp_path / "o.srt"
    run([FIX_CLI, src, "-o", out, "--dict", d, "--learn-hits"])
    text = out.read_text(encoding="utf-8")
    assert "대시보드" in text and "국가기록원" in text
    stats = run([DICT_CLI, "--dict", d, "stats"])
    assert stats.returncode == 0


def test_suggest_finds_mixed_and_near(tmp_path):
    data, _ = load_dict(None)
    text = "프RAG 해서 대시보두를 열고 장기기업 기능을 봤다"
    cands = {c["token"]: c for c in ko_asr.suggest(text, data)}
    assert "프RAG" in cands and cands["프RAG"]["reason"] == "mixed"
    assert "대시보두를" in cands and cands["대시보두를"]["nearest"] == "대시보드"
    # 이미 사전에 있는 것은 후보가 아니다
    known = {r["wrong"] for r in data["rules"]}
    assert all(c["token"] not in known for c in cands.values())


def test_suggest_ignores_dictionary_words(tmp_path):
    data, _ = load_dict(None)
    cands = ko_asr.suggest("국가기록원 아카이브 대시보드", data)
    assert all(c["token"] not in ("국가기록원", "아카이브", "대시보드") for c in cands)
