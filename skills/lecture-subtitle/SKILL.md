---
name: lecture-subtitle
description: 강의·연수·회의 영상에서 한국어 자막 4종(SRT·VTT·MD·HTML)을 만들고 검수까지 끝낸다. "자막 만들어", "강의 영상 자막", "유튜브 자막 추출", "무성 필름 분석" 요청에 사용한다.
---

# lecture-subtitle — 강의 자막 제작 절차

## 0. 입력 확인 (30초)

| 확인 | 이유 | 조치 |
|---|---|---|
| 음성 트랙이 있나 | 무성 필름이면 인식 대신 장면 분석 | `ffprobe -select_streams a` 또는 `--mode auto` |
| 길이 | 1시간 이상은 GPU·모델 상향 | `--model medium --device cuda` |
| 언어 | 한국어 기본, 외국어면 `--language auto` | 자동 감지 결과를 로그에서 확인 |
| 저작권 | 유튜브 URL은 권한 있는 영상만 | 본인 채널·내부 교육 자료 |

## 1. 생성

```bash
subtitle-gen "강의.mp4"                      # 4포맷 동시 (한국어는 오인식 사전 자동 보정)
subtitle-gen "https://youtu.be/XXXX" -o 강의자막
subtitle-gen "무성필름.mp4"                   # 자동 → 장면 분석
subtitle-gen "회의.mp4" --model medium --device cuda
subtitle-gen "강의.mp4" --no-fix-ko           # 사전 보정 없이 원본 인식 그대로
```

출력은 입력과 같은 폴더에 `이름.srt/.vtt/.md/.html`. HTML은 파형과(10분 이하) 오디오까지
내장되어 링크 하나로 공유할 수 있다. 한국어 인식 뒤에는 **오인식 누적 사전**(`ko-asr-dict`)을
자동으로 통과시키고, 바뀐 내역을 `이름.ko-fix.json`에 남긴다(스킬 `ko-asr-fix`).

## 2. 검수 (생략 금지)

```bash
python3 scripts/subtitle_qa.py "강의.srt" --json qa.json
```

- 반려되면 **파일을 고치지 말고 원인을 먼저 본다.** CPS 초과는 대부분 인식 오류가 아니라
  자막 분절 문제다(한 큐에 두 문장이 들어감).
- 장면 분석 결과(`[장면 N]`)는 자막이 아니라 목차다. 사람이 읽을 캡션이 필요하면 별도 작성.
- 오인식이 남아 있으면 사전 보정을 돌린 뒤 다시 검수한다:
  `python3 scripts/ko_asr_fix.py 강의.srt --suggest` → `ko-dict suggest`로 후보 확인(스킬 `ko-asr-fix`).

## 3. 사람이 봐야 하는 것

기계가 못 잡는 결함만 본다.

1. **고유명사** — 기관명·인명·문서번호. 인식 결과를 그대로 믿지 않는다.
2. **숫자** — 날짜·조항 번호·통계. `이천이십육`/`2026` 혼용 확인.
3. **문장 경계** — 자막이 문장 중간에서 끊겨 의미가 뒤집히는 곳.
4. **전문용어** — 기록관리 용어는 용어집과 대조(이 조직은 `pptxformoroco` 저장소의 510선 참조).

## 4. 납품

| 대상 | 형식 |
|---|---|
| 유튜브·재생기 | `.srt` |
| 웹 플레이어 | `.vtt` |
| 문서·노션 | `.md` |
| 링크 공유 | `.html` |

파일명은 `YYYYMMDD_제목_버전.srt`로. 같은 영상의 재생성본은 버전을 올린다.

## 실패했을 때

| 증상 | 원인 | 조치 |
|---|---|---|
| `ffmpeg를 찾을 수 없습니다` | PATH 미등록 | `winget install Gyan.FFmpeg` 후 터미널 재시작 |
| 모델 다운로드 실패 | 프록시·용량 | `--model small`로 축소, 캐시 경로 확인 |
| 무음 구간에서 이상한 문장 | Whisper 환각 | `--language ko` 고정 + VAD 기본값 유지 |
| GPU DLL 오류 | CUDA 미설치 | `--device cpu` 또는 `.[gpu]` 설치 |
