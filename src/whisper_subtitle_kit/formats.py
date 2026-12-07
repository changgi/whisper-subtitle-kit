"""자막 포맷 저장 모듈: SRT / VTT / Markdown / HTML."""

import html
from datetime import datetime


# ==================== 타임스탬프 ====================

def ts_srt(seconds: float) -> str:
    """SRT 타임스탬프 (HH:MM:SS,mmm)"""
    ms = int(round(seconds * 1000))
    h, ms = divmod(ms, 3600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def ts_vtt(seconds: float) -> str:
    """VTT 타임스탬프 (HH:MM:SS.mmm) - 콤마 대신 마침표"""
    return ts_srt(seconds).replace(",", ".")


def ts_simple(seconds: float) -> str:
    """MD/HTML용 간략 타임스탬프 (HH:MM:SS)"""
    s = int(seconds)
    h, s = divmod(s, 3600)
    m, s = divmod(s, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


# ==================== 포맷별 저장 ====================

def write_srt(segs, path: str):
    with open(path, "w", encoding="utf-8") as f:
        for i, s in enumerate(segs, start=1):
            f.write(f"{i}\n")
            f.write(f"{ts_srt(s['start'])} --> {ts_srt(s['end'])}\n")
            f.write(f"{s['text']}\n\n")


def write_vtt(segs, path: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write("WEBVTT\n\n")
        for i, s in enumerate(segs, start=1):
            f.write(f"{i}\n")
            f.write(f"{ts_vtt(s['start'])} --> {ts_vtt(s['end'])}\n")
            f.write(f"{s['text']}\n\n")


def write_md(segs, path: str, title: str, source: str, language: str):
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"# {title}\n\n")
        f.write(f"- 원본: {source}\n")
        f.write(f"- 생성일: {datetime.now().strftime('%Y-%m-%d %H:%M')}\n")
        f.write(f"- 언어: {language} / 자막 수: {len(segs)}개\n\n")
        f.write("## 타임스탬프별 자막\n\n")
        for s in segs:
            f.write(f"- **[{ts_simple(s['start'])}]** {s['text']}\n")
        f.write("\n## 전체 텍스트\n\n")
        f.write(" ".join(s["text"] for s in segs))
        f.write("\n")


HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<style>
  body {{
    font-family: 'Malgun Gothic', 'Apple SD Gothic Neo', sans-serif;
    max-width: 860px; margin: 0 auto; padding: 40px 24px;
    background: #fafafa; color: #222; line-height: 1.7;
  }}
  h1 {{ font-size: 1.6em; border-bottom: 3px solid #4a6fa5; padding-bottom: 10px; }}
  .meta {{ color: #777; font-size: 0.9em; margin-bottom: 32px; }}
  .seg {{
    display: flex; gap: 16px; padding: 10px 14px; border-radius: 8px;
    margin-bottom: 4px; background: #fff; border: 1px solid #eee;
  }}
  .seg:hover {{ background: #eef3fa; }}
  .time {{
    flex: 0 0 76px; color: #4a6fa5; font-weight: bold;
    font-family: Consolas, monospace; font-size: 0.9em; padding-top: 2px;
  }}
  .text {{ flex: 1; }}
  .text img {{
    display: block; max-width: 320px; margin-top: 6px;
    border: 1px solid #ccc; border-radius: 4px;
  }}
  .fulltext {{
    margin-top: 40px; padding: 24px; background: #fff;
    border-left: 4px solid #4a6fa5; border-radius: 0 8px 8px 0;
  }}
  .fulltext h2 {{ margin-top: 0; font-size: 1.2em; }}
  footer {{ margin-top: 40px; color: #aaa; font-size: 0.8em; text-align: center; }}
</style>
</head>
<body>
<h1>{title}</h1>
<div class="meta">원본: {source} &nbsp;|&nbsp; 생성일: {created} &nbsp;|&nbsp; 언어: {language} &nbsp;|&nbsp; 자막 {count}개</div>
{segments}
<div class="fulltext">
<h2>전체 텍스트</h2>
<p>{fulltext}</p>
</div>
<footer>whisper-subtitle-kit으로 생성된 자막입니다.</footer>
</body>
</html>
"""


def write_html(segs, path: str, title: str, source: str, language: str):
    def _seg_div(s):
        img = (f'<img src="{s["image"]}" loading="lazy" alt="">'
               if s.get("image") else "")
        return (f'<div class="seg"><div class="time">{ts_simple(s["start"])}</div>'
                f'<div class="text">{html.escape(s["text"])}{img}</div></div>')

    seg_html = "\n".join(_seg_div(s) for s in segs)
    fulltext = html.escape(" ".join(s["text"] for s in segs))
    page = HTML_TEMPLATE.format(
        title=html.escape(title),
        source=html.escape(source),
        created=datetime.now().strftime("%Y-%m-%d %H:%M"),
        language=language,
        count=len(segs),
        segments=seg_html,
        fulltext=fulltext,
    )
    with open(path, "w", encoding="utf-8") as f:
        f.write(page)


def save_all(segs, base: str, title: str, source: str, language: str) -> list:
    """base 경로 기준으로 SRT/VTT/MD/HTML 4종 파일을 저장하고 경로 목록 반환"""
    outputs = {
        base + ".srt":  lambda p: write_srt(segs, p),
        base + ".vtt":  lambda p: write_vtt(segs, p),
        base + ".md":   lambda p: write_md(segs, p, title, source, language),
        base + ".html": lambda p: write_html(segs, p, title, source, language),
    }
    saved = []
    for path, writer in outputs.items():
        writer(path)
        saved.append(path)
        print(f"  저장: {path}")
    return saved
