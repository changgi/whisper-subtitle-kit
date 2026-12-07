"""자막 생성 CLI: mp4 / 음성파일 / 유튜브 URL -> SRT + VTT + MD + HTML.

음성이 없는(무성) 영상은 장면 전환 감지 기반 시각 분석으로 자동 전환한다.

사용법:
    subtitle-gen "C:\\videos\\강의영상.mp4"
    subtitle-gen "https://www.youtube.com/watch?v=XXXXXXX" -o 유튜브자막
    subtitle-gen "무성필름.mp4"                    # 음성 없음 -> 자동 시각 분석
    subtitle-gen "필름.mp4" --mode visual          # 시각 분석 강제
"""

import argparse
import os
import sys
import tempfile

from .downloader import is_url, download_audio, download_video
from .formats import save_all
from . import visual


def _run_visual(input_path: str, threshold: float):
    """무성 영상 시각 분석. 세그먼트({start,end,text,image})와 'visual' 반환."""
    if not visual.ffmpeg_available():
        sys.exit("오류: 시각 분석에는 ffmpeg/ffprobe가 필요합니다.\n"
                 "  Windows: winget install Gyan.FFmpeg (설치 후 PowerShell 재시작)")
    print("시각 분석 중 (장면 전환 감지)...")
    segs = visual.detect_scene_segments(input_path, threshold=threshold)
    print(f"장면/구간 {len(segs)}개 감지")
    return segs, "visual"


def _run_audio(input_path: str, args, language):
    """음성 인식. (세그먼트, 감지언어) 반환. faster-whisper는 지연 임포트."""
    from .transcriber import transcribe
    compute_type = args.compute or ("float16" if args.device == "cuda" else "int8")
    return transcribe(input_path, args.model, args.device, compute_type, language)


def _process(input_path: str, args, language):
    """모드에 따라 음성 인식 / 시각 분석을 수행하고 (세그먼트, 언어표기) 반환."""
    if args.mode == "visual":
        return _run_visual(input_path, args.scene_threshold)

    # audio / auto 공통: 음성 트랙 사전 확인 (auto일 때만 전환)
    if args.mode == "auto" and visual.ffmpeg_available() \
            and not visual.has_audio(input_path):
        print("음성 트랙 없음 -> 시각 분석 모드로 전환합니다.")
        return _run_visual(input_path, args.scene_threshold)

    segs, detected = _run_audio(input_path, args, language)

    # auto: 음성 트랙은 있으나 발화가 전혀 없는 경우(무성 릴의 무음 트랙 등)
    if not segs and args.mode == "auto" and visual.ffmpeg_available():
        print("인식된 발화 없음 -> 시각 분석 모드로 전환합니다.")
        return _run_visual(input_path, args.scene_threshold)
    return segs, detected


def main():
    parser = argparse.ArgumentParser(
        prog="subtitle-gen",
        description="mp4/음성파일/유튜브 URL -> SRT+VTT+MD+HTML 자막 동시 생성 "
                    "(무성 영상은 장면 분석으로 자동 전환)")
    parser.add_argument("input", help="mp4·mp3·wav·m4a 파일 경로 또는 유튜브 URL")
    parser.add_argument("--mode", choices=["auto", "audio", "visual"], default="auto",
                        help="auto: 음성 없으면 시각 분석 전환(기본) / "
                             "audio: 음성 인식만 / visual: 장면 분석 강제")
    parser.add_argument("--scene-threshold", type=float, default=0.3,
                        help="장면 전환 감지 민감도 0~1, 낮을수록 민감 (기본 0.3)")
    parser.add_argument("--model", default="small",
                        help="tiny/base/small/medium/large-v3 (기본: small)")
    parser.add_argument("--device", default="cpu", help="cpu 또는 cuda")
    parser.add_argument("--compute", default=None,
                        help="int8(CPU 기본) / float16(GPU 기본)")
    parser.add_argument("--language", default="ko",
                        help="언어 코드 (기본: ko, 자동감지는 auto)")
    parser.add_argument("-o", "--output", default=None,
                        help="출력 파일 기본이름 (확장자 없이, 예: 강의자막)")
    args = parser.parse_args()

    language = None if args.language == "auto" else args.language

    if is_url(args.input):
        # 유튜브 등 URL: 시각 분석이 필요하면 영상까지 받아야 함
        need_video = args.mode in ("visual", "auto")
        with tempfile.TemporaryDirectory() as workdir:
            media_path = (download_video(args.input, workdir) if need_video
                          else download_audio(args.input, workdir))
            segs, detected = _process(media_path, args, language)
            base = os.path.splitext(args.output or "output")[0]
            print("자막 파일 생성 중...")
            save_all(segs, base, base, args.input, detected)
    else:
        if not os.path.exists(args.input):
            sys.exit(f"파일을 찾을 수 없습니다: {args.input}")
        segs, detected = _process(args.input, args, language)
        base = os.path.splitext(args.output or args.input)[0]
        title = os.path.basename(base)
        print("자막 파일 생성 중...")
        save_all(segs, base, title, os.path.basename(args.input), detected)

    kind = "장면 분석" if detected == "visual" else "자막"
    print(f"\n완료: 총 {len(segs)}개 {kind}, 4개 포맷(srt/vtt/md/html) 생성")


if __name__ == "__main__":
    main()