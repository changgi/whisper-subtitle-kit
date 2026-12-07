#!/usr/bin/env python3
"""make_brand_assets.py — 파비콘·공유 카드(OG) 생성 (whisper-subtitle-kit)
    python3 scripts/make_brand_assets.py
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs"

BRAND = {
    "title": "whisper-subtitle-kit",
    "sub": "강의 영상 한 편이 SRT·VTT·MD·HTML 자막 4종으로",
    "footer": "whisper.archives.ai.kr · GitHub changgi",
    "bg": (7, 11, 18),
    "accent": (184, 243, 106),
    "accent2": (92, 215, 240),
    "ink": (238, 244, 255),
    "dim": (180, 195, 219),
}

FAVICON = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" role="img" aria-label="자막">
  <rect width="64" height="64" rx="14" fill="#070b12"/>
  <g fill="#b8f36a">
    <rect x="12" y="26" width="4" height="12" rx="2"/>
    <rect x="19" y="18" width="4" height="28" rx="2"/>
    <rect x="26" y="23" width="4" height="18" rx="2"/>
    <rect x="33" y="14" width="4" height="36" rx="2"/>
    <rect x="40" y="22" width="4" height="20" rx="2"/>
    <rect x="47" y="27" width="4" height="10" rx="2"/>
  </g>
</svg>
"""


def make_og() -> None:
    try:
        from PIL import Image, ImageDraw, ImageFont
    except Exception:  # noqa: BLE001
        print("Pillow 없음 — og.png 생략")
        return

    W, H = 1200, 630
    img = Image.new("RGB", (W, H), BRAND["bg"])
    d = ImageDraw.Draw(img)
    for x in range(W):
        t = x / W
        d.line([(x, 0), (x, H)], fill=(int(7 + 12 * t), int(11 + 20 * t), int(18 + 34 * t)))

    # 파형 모티프
    import math
    for i in range(70):
        x = 80 + i * 15
        amp = int(30 + 55 * abs(math.sin(i * 0.55)) + 18 * abs(math.sin(i * 1.7)))
        d.rounded_rectangle([x, 470 - amp // 2, x + 5, 470 + amp // 2], radius=3,
                            fill=BRAND["accent2"] if i % 2 else BRAND["accent"])

    def font(size: int, bold: bool = False):
        root = Path(__file__).resolve().parent.parent
        name = "NotoSansKR-700.ttf" if bold else "NotoSansKR-400.ttf"
        for c in (root.parent.parent / ".fonts" / name,
                  Path.home() / ".fonts" / name,
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold else
                  "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"):
            if Path(c).exists():
                try:
                    return ImageFont.truetype(str(c), size)
                except OSError:
                    continue
        return ImageFont.load_default()

    d.text((80, 120), BRAND["title"], font=font(60, True), fill=BRAND["ink"])
    d.text((80, 210), BRAND["sub"], font=font(32), fill=BRAND["dim"])
    d.line([(80, 290), (380, 290)], fill=BRAND["accent"], width=6)
    d.text((80, 330), "SRT · VTT · Markdown · HTML — 한 번에", font=font(26), fill=BRAND["dim"])
    d.text((80, 560), BRAND["footer"], font=font(24), fill=BRAND["dim"])

    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / "og.png", optimize=True)
    print(f"og.png 생성: {OUT / 'og.png'} ({W}×{H})")


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "favicon.svg").write_text(FAVICON, encoding="utf-8")
    print(f"favicon.svg 생성: {OUT / 'favicon.svg'}")
    make_og()
    return 0


if __name__ == "__main__":
    sys.exit(main())
