"""실시간 한국어 음성인식: Silero VAD + faster-whisper.

사용법:
    realtime-stt                       # 기본 (small, cpu)
    realtime-stt --model medium --device cuda
"""

import argparse
import queue
import sys

import numpy as np
import sounddevice as sd
from faster_whisper import WhisperModel
from silero_vad import load_silero_vad, VADIterator

SAMPLE_RATE = 16000   # Whisper/Silero 모두 16kHz 요구
CHUNK_SIZE = 512      # Silero VAD 요구 프레임 크기 (16kHz 기준 512 샘플 = 32ms)


def main():
    parser = argparse.ArgumentParser(
        prog="realtime-stt",
        description="마이크 입력 실시간 한국어 음성인식 (Silero VAD + faster-whisper)")
    parser.add_argument("--model", default="small",
                        help="tiny/base/small/medium/large-v3 (기본: small)")
    parser.add_argument("--device", default="cpu", help="cpu 또는 cuda")
    parser.add_argument("--compute", default=None,
                        help="int8(CPU 기본) / float16(GPU 기본)")
    parser.add_argument("--language", default="ko", help="언어 코드 (기본: ko)")
    parser.add_argument("--mic", type=int, default=None,
                        help="마이크 장치 번호 (미지정 시 기본 장치)")
    parser.add_argument("--max-speech", type=int, default=30,
                        help="한 발화 최대 길이 초 (기본: 30)")
    args = parser.parse_args()

    compute_type = args.compute or ("float16" if args.device == "cuda" else "int8")

    print("모델 로딩 중...")
    vad_model = load_silero_vad(onnx=True)
    vad_iterator = VADIterator(
        vad_model,
        threshold=0.5,                 # 음성 판정 민감도 (낮출수록 민감)
        sampling_rate=SAMPLE_RATE,
        min_silence_duration_ms=500,   # 이 시간 이상 침묵이면 발화 종료
        speech_pad_ms=100,
    )
    whisper = WhisperModel(args.model, device=args.device, compute_type=compute_type)
    print(f"준비 완료 (whisper={args.model}, device={args.device}). "
          f"말씀하세요. Ctrl+C로 종료.\n")

    audio_q = queue.Queue()

    def audio_callback(indata, frames, time_info, status):
        if status:
            print(status, file=sys.stderr)
        audio_q.put(indata[:, 0].copy())   # float32 mono

    def do_transcribe(audio: np.ndarray) -> str:
        segments, _ = whisper.transcribe(
            audio,
            language=args.language,
            beam_size=5,
            vad_filter=False,    # 이미 외부 VAD로 잘랐으므로 비활성화
        )
        return "".join(seg.text for seg in segments).strip()

    speech_buf = []          # 현재 발화 오디오
    pre_buf = []             # 발화 시작 전 프레임 (선행 버퍼, 앞부분 잘림 방지)
    pre_pad_chunks = 5
    recording = False

    with sd.InputStream(
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocksize=CHUNK_SIZE,
        device=args.mic,
        callback=audio_callback,
    ):
        while True:
            chunk = audio_q.get()

            pre_buf.append(chunk)
            if len(pre_buf) > pre_pad_chunks:
                pre_buf.pop(0)

            event = vad_iterator(chunk)

            if event is not None and "start" in event:
                recording = True
                speech_buf = list(pre_buf)
                print("● 음성 감지...", end="", flush=True)

            elif recording:
                speech_buf.append(chunk)

                ended = event is not None and "end" in event
                too_long = (len(speech_buf) * CHUNK_SIZE
                            >= SAMPLE_RATE * args.max_speech)

                if ended or too_long:
                    recording = False
                    audio = np.concatenate(speech_buf)
                    speech_buf = []
                    print(" 인식 중...", end="", flush=True)
                    text = do_transcribe(audio)
                    print(f"\r>> {text}" if text else "\r(인식 결과 없음)")


def run():
    try:
        main()
    except KeyboardInterrupt:
        print("\n종료합니다.")


if __name__ == "__main__":
    run()
