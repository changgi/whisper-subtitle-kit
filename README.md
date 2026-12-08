# whisper-subtitle-kit

**강의 영상 한 편이 자막 4종이 되는 시간** — faster-whisper 기반 한국어 자막 생성·실시간 인식 도구

**[소개·자막 스튜디오](https://whisper.archives.ai.kr)** · MIT · Python 3.10+

mp4·음성 파일·유튜브 URL을 넣으면 **SRT · VTT · Markdown · HTML** 자막이 한 번에 나옵니다.
음성이 없는 필름은 장면 전환을 감지해 시각 자막으로 전환합니다. 모든 처리는 로컬에서 —
강의 원본이 외부로 나가지 않고 API 비용도 0원입니다.

## 핵심 기능

| 기능 | 내용 |
|---|---|
| 4포맷 동시 출력 | `.srt` 재생기·유튜브 / `.vtt` 웹 플레이어 / `.md` 노션·옵시디언 / `.html` 공유 뷰어 |
| 무성 영상 대응 | `--mode auto`가 음성 트랙·발화 유무를 확인하고 장면 분석으로 전환 |
| 실시간 인식 | `realtime-stt` — Silero VAD + faster-whisper, 마이크 즉시 자막 |
| 미디어 임베드 | HTML에 파형 이미지, 10분 이하 음성은 재생 오디오까지 data URI |
| 한국어 기본 | `--language ko`(기본) / `auto`로 100여 개 언어 감지 |
| 자막 검수 하네스 | `scripts/subtitle_qa.py` — CPS·줄 길이·겹침·BOM 7규칙 |

## 설치

```bash
git clone https://github.com/changgi/whisper-subtitle-kit
cd whisper-subtitle-kit
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
pip install -e "."

# GPU (선택)
pip install -e ".[gpu]"
```

ffmpeg가 필요합니다(유튜브·시각 분석·임베드):
`winget install Gyan.FFmpeg` (Windows) · `brew install ffmpeg` (macOS) · `sudo apt install ffmpeg` (Ubuntu)

## 사용법

```bash
# 강의 영상 → 같은 폴더에 4포맷
subtitle-gen "강의영상.mp4"

# 유튜브 URL (-o는 확장자 없이 기본이름)
subtitle-gen "https://www.youtube.com/watch?v=XXXXXXX" -o 유튜브자막

# 무성 필름 — 자동으로 장면 분석
subtitle-gen "무성필름.mp4"

# GPU + 모델 상향
subtitle-gen "강의.mp4" --model medium --device cuda

# 실시간 마이크 인식
realtime-stt --model medium --device cuda
```

| 옵션 | 설명 | 기본 |
|---|---|---|
| `--mode` | `auto` / `audio` / `visual` | auto |
| `--model` | tiny · base · small · medium · large-v3 | small |
| `--device` | cpu · cuda | cpu |
| `--compute` | int8 · float16 | cpu→int8, cuda→float16 |
| `--language` | 언어 코드, `auto`면 자동 감지 | ko |
| `-o, --output` | 출력 기본이름 | 입력 파일명 |
| `--scene-threshold` | 장면 전환 감도 0~1 | 0.3 |

## 자막 검수

```bash
python3 scripts/subtitle_qa.py output/강의.srt --json qa.json
```

| 규칙 | 검사 | 기본값 |
|---|---|---|
| R1 | 시간 역전·겹침 | — |
| R2 | 초당 글자 수 | ≤ 20 |
| R3 | 한 자막 글자·줄 수 | ≤ 42자 · 2줄 |
| R4 | 자막 간 간격 | ≥ 0.06초 |
| R5 | 빈 자막 | 0 |
| R6 | 최소 표시 시간 | ≥ 0.5초 |
| R7 | BOM 없는 UTF-8 | — |

반려되면 파일을 고치기 전에 **분절 문제인지 인식 문제인지**를 먼저 봅니다(스킬 `subtitle-qa`).

## 저장소 구조

```
whisper-subtitle-kit/
├── src/whisper_subtitle_kit/
│   ├── cli.py            # subtitle-gen
│   ├── transcriber.py    # faster-whisper 인식
│   ├── downloader.py     # yt-dlp 다운로드
│   ├── formats.py        # SRT·VTT·MD·HTML 저장
│   ├── visual.py         # 무성 영상 장면 분석
│   ├── embed.py          # 파형·오디오 data URI
│   └── realtime.py       # realtime-stt
├── scripts/
│   ├── subtitle_qa.py    # 자막 품질 게이트
│   ├── build_demo_data.py# 사이트 실측 데이터
│   ├── make_brand_assets.py
│   └── quality_gate.py   # 저장소 하네스
├── skills/               # lecture-subtitle · subtitle-qa
├── tests/                # pytest 19 (포맷·QA·시각 파싱)
└── docs/                 # GitHub Pages 자막 스튜디오
```

## 에이전트 스킬

| 스킬 | 하는 일 |
|---|---|
| [`lecture-subtitle`](skills/lecture-subtitle/SKILL.md) | 입력 확인 → 생성 → 검수 → 납품 형식 선택 |
| [`subtitle-qa`](skills/subtitle-qa/SKILL.md) | 규칙별 반려 사유와 수정 방법, 기준 변경 원칙 |

## 품질 하네스

```bash
python3 scripts/quality_gate.py            # 전체
python3 scripts/quality_gate.py --quick    # 문서·구문만
```

| 게이트 | 검사 |
|---|---|
| G1 layout | 패키지·스킬·문서 필수 파일 |
| G2 syntax | src·scripts·tests 구문 |
| G3 tests | pytest 19 |
| G4 subtitle | 표본 31자막 생성 → 4포맷 → 자막 QA 통과, 겹친 자막은 반려되는지까지 |
| G5 docs | 페이지 규칙 + demo.json 정합(SRT 실제 출력 포함) |
| G6 secrets | 평문 키·토큰 0건 |

## 출력물

| 포맷 | 용도 |
|---|---|
| `.srt` | 팟플레이어·VLC·유튜브 자막 업로드 |
| `.vtt` | HTML5 `<track>` |
| `.md` | 옵시디언·노션 문서화(타임스탬프 + 전체 텍스트) |
| `.html` | 브라우저 자막 뷰어(파형·오디오 임베드 가능) |

## 팁

- 첫 실행 시 모델을 내려받습니다(small 약 500MB, medium 약 1.5GB). 이후 오프라인 동작.
- 한국어는 `small` 이상 권장, 긴 영상은 GPU + `medium` 이상.
- 유튜브 콘텐츠는 권한이 있는 영상(본인 채널·내부 교육)에만 사용하세요.
- 자막 재생성 시 기존 파일을 덮어씁니다 — 버전을 남기려면 `-o 제목_v2`로 지정하세요.

## 라이선스

MIT License · © 2026 송창기

참고 프로젝트: [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [silero-vad](https://github.com/snakers4/silero-vad) · [yt-dlp](https://github.com/yt-dlp/yt-dlp)

<!-- handoff:start -->
## 이어서 분석 — 제품군 연계 (`hub-nav` · `?q=` · `?inspect=`)

이 사이트는 `hub/hub-nav.js`(제품군 **G3**)를 쓰고, 아래 형제 도구로 맥락을 넘긴다.
자막 생성·검수 → 필름·릴 프레임 판독.

| 도구 | 주소 | 넘기는 값 |
|---|---|---|
| cbi-reel-scanner | https://cbi.archives.ai.kr/?inspect=reels | `?inspect=reels` |

받는 쪽 규칙은 같다 — `?q=<문구>`는 120자로 자르고 제어문자를 지운 뒤 화면에는 `textContent`로만 넣는다.
검색·필터가 있는 도구는 그 문구로 바로 좁히고, 없으면 「이어받은 질의」로만 남긴다.
`?inspect=<값>`은 그 도구의 특정 구역·샘플·실험실을 바로 연다.
<!-- handoff:end -->
