#!/usr/bin/env python3
"""ko_asr_fix.py — 설치 없이 쓰는 자막 보정 진입점.

    python3 scripts/ko_asr_fix.py 자막.srt                 # 자막.fixed.srt + 리포트
    python3 scripts/ko_asr_fix.py 자막.vtt -o 고침.vtt --learn-hits
    python3 scripts/ko_asr_fix.py 자막.srt --dry-run --suggest

본체는 src/whisper_subtitle_kit/ko_asr.py 다(pip 설치 시 `subtitle-fix` 명령과 같은 코드).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from whisper_subtitle_kit.ko_cli import fix_main  # noqa: E402

if __name__ == "__main__":
    sys.exit(fix_main())
