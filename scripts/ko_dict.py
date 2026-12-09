#!/usr/bin/env python3
"""ko_dict.py — 설치 없이 쓰는 오인식 사전 관리 진입점.

    python3 scripts/ko_dict.py list
    python3 scripts/ko_dict.py add "데시보드" "대시보드" --domain IT --note "ㅐ/ㅔ"
    python3 scripts/ko_dict.py guard "국가기록원" --variants "국가 기록원"
    python3 scripts/ko_dict.py suggest 자막.srt
    python3 scripts/ko_dict.py validate

본체는 src/whisper_subtitle_kit/ko_cli.py 다(pip 설치 시 `ko-dict` 명령과 같은 코드).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from whisper_subtitle_kit.ko_cli import dict_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(dict_main())
