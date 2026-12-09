"""faster-whisper 음성 인식 모듈."""

from faster_whisper import WhisperModel

from .audio_io import load_audio_16k
from .formats import ts_simple


def transcribe(input_path: str, model_size: str = "small", device: str = "cpu",
               compute_type: str = "int8", language: str = "ko"):
    """faster-whisper로 인식하고 (세그먼트 리스트, 감지 언어)를 반환.

    language=None이면 자동 감지.
    오디오는 ffmpeg 로 16kHz 모노 배열로 만들어 넘긴다(audio_io 참고) — PyAV 버전
    호환 문제(av 19 × faster-whisper 1.2.1)를 피하고, 영상·오디오 포맷을 가리지 않는다.
    """
    print(f"모델 로딩 중... ({model_size}, {device})")
    model = WhisperModel(model_size, device=device, compute_type=compute_type)

    print(f"인식 중: {input_path}")
    audio = load_audio_16k(input_path)
    segments, info = model.transcribe(
        audio,
        language=language,          # None이면 자동 감지
        beam_size=5,
        vad_filter=True,            # 무음 구간 스킵 (환각 방지 + 속도 향상)
        vad_parameters=dict(min_silence_duration_ms=500),
    )
    print(f"감지된 언어: {info.language} (확률 {info.language_probability:.2f})")

    results = []
    for seg in segments:
        text = seg.text.strip()
        if not text:
            continue
        results.append({"start": seg.start, "end": seg.end, "text": text})
        print(f"\r  {ts_simple(seg.end)} 까지 처리 ({len(results)}개 자막)",
              end="", flush=True)
    print()
    return results, info.language
