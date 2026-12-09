# whisper-subtitle-kit

**강의 영상 한 편이 자막 4종이 되는 시간** — faster-whisper 기반 한국어 자막 생성·실시간 인식·**한글 오인식 누적 사전** 도구

**[소개·자막 스튜디오](https://whisper.archives.ai.kr)** · MIT · Python 3.10+

mp4·음성 파일·유튜브 URL을 넣으면 **SRT · VTT · Markdown · HTML** 자막이 한 번에 나옵니다.
음성이 없는 필름은 장면 전환을 감지해 시각 자막으로 전환합니다. 모든 처리는 로컬에서 —
강의 원본이 외부로 나가지 않고 API 비용도 0원입니다.

**v1.2** — 한국어 오인식은 이제 **사전**으로 배웁니다. `데시보드 → 대시보드`, `드RAG → 드래그`,
`장기기업 → 장기 기억`처럼 Whisper가 반복해서 틀리는 말을 `ko-asr-dict.json`에 쌓고,
SRT·VTT를 **타임코드 그대로** 고칩니다. 다음 영상은 그 오류를 사람이 다시 보지 않습니다.

## 핵심 기능

| 기능 | 내용 |
|---|---|
| 4포맷 동시 출력 | `.srt` 재생기·유튜브 / `.vtt` 웹 플레이어 / `.md` 노션·옵시디언 / `.html` 공유 뷰어 |
| 한글 오인식 누적 사전 | `subtitle-fix` — 타임코드 보존 치환 + 변경 리포트(JSON/MD), 새 오인식은 `ko-dict add` |
| 무성 영상 대응 | `--mode auto`가 음성 트랙·발화 유무를 확인하고 장면 분석으로 전환 |
| 실시간 인식 | `realtime-stt` — Silero VAD + faster-whisper, 마이크 즉시 자막 |
| 미디어 임베드 | HTML에 파형 이미지, 10분 이하 음성은 재생 오디오까지 data URI |
| 한국어 기본 | `--language ko`(기본) / `auto`로 100여 개 언어 감지 |
| 자막 검수 하네스 | `scripts/subtitle_qa.py` — CPS·줄 길이·겹침·BOM 7규칙 |

## 한글 오인식 누적 사전 (ko-asr-dict)

Whisper는 강의·회의 한국어에서 같은 말을 같은 방식으로 틀립니다. 한 번 찾은 오인식을 사전에
적으면 다음 영상부터는 기계가 먼저 고칩니다. **고친 내역은 전부 리포트로 남습니다.**

```bash
# 1) 보정 — 타임코드는 바이트 그대로, 원본은 .bak 으로 보존
python3 scripts/ko_asr_fix.py "강의.srt"                 # 강의.fixed.srt + .ko-fix.json/.md
python3 scripts/ko_asr_fix.py "강의.srt" --dry-run --suggest   # 무엇이 바뀔지 먼저 본다

# 2) 새 오인식 찾기 → 사전에 누적
python3 scripts/ko_dict.py suggest "강의.fixed.srt"
python3 scripts/ko_dict.py add "데시보드" "대시보드" --domain IT --note "ㅐ/ㅔ 혼동"
python3 scripts/ko_dict.py guard "국가기록원" --variants "국가 기록원,국립 기록원"
python3 scripts/ko_dict.py validate      # 중복·충돌·위험
python3 scripts/ko_dict.py stats         # 도메인·적중 통계

# 3) 생성 단계에서 자동 적용 (기본 켬)
subtitle-gen "강의.mp4"                  # → 이름.ko-fix.json 에 변경 내역
```

| 보장 | 방법 |
|---|---|
| 타임코드·자막 번호 불변 | 시간 줄은 문자열 그대로 옮겨 쓴다(본문만 치환) |
| 연쇄 치환 없음 | 원본을 한 번만 왼쪽에서 오른쪽으로 읽는다(`A→B`, `B→C` 규칙이 `A→C`가 되지 않음) |
| 긴 패턴 우선 | `장기기업`이 `기업`보다 먼저 걸린다 |
| 고유명사 보호 | 보호어(`피클`·`국가기록원`·`아카이브`) 안은 어떤 규칙도 못 들어간다 |
| 인코딩 | UTF-8(BOM)·CP949 읽기 → 항상 UTF-8/LF 쓰기(한글 깨짐 0) |
| 과보정 방지 | `risk` 단계 + `--max-risk low` + `ko-dict disable` + `validate` |

사전은 `src/whisper_subtitle_kit/data/ko-asr-dict.json`(규칙 63 · 보호어 37)이며,
`KO_ASR_DICT` 환경변수나 `--dict`로 사용자 사전을 따로 둘 수 있습니다.
스킬: [`ko-asr-fix`](skills/ko-asr-fix/SKILL.md).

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
│   ├── ko_asr.py         # 한글 오인식 사전·보정기(타임코드 보존)
│   ├── ko_cli.py         # subtitle-fix · ko-dict
│   ├── data/ko-asr-dict.json  # 누적 사전(규칙·보호어)
│   ├── audio_io.py       # 오디오 → 16kHz 모노 배열(PyAV 버전 호환 우회)
│   ├── transcriber.py    # faster-whisper 인식
│   ├── downloader.py     # yt-dlp 다운로드
│   ├── formats.py        # SRT·VTT·MD·HTML 저장
│   ├── visual.py         # 무성 영상 장면 분석
│   ├── embed.py          # 파형·오디오 data URI
│   └── realtime.py       # realtime-stt
├── scripts/
│   ├── subtitle_qa.py    # 자막 품질 게이트
│   ├── ko_asr_fix.py     # 설치 없이 쓰는 보정 CLI(subtitle-fix)
│   ├── ko_dict.py        # 설치 없이 쓰는 사전 관리(ko-dict)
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
| [`ko-asr-fix`](skills/ko-asr-fix/SKILL.md) | 오인식 보정 → 후보 찾기 → 사전 누적 → 자동화 |

## 품질 하네스

```bash
python3 scripts/quality_gate.py            # 전체
python3 scripts/quality_gate.py --quick    # 문서·구문만
```

| 게이트 | 검사 |
|---|---|
| G1 layout | 패키지·스킬·문서 필수 파일 |
| G2 syntax | src·scripts·tests 구문 |
| G3 tests | pytest 51 (포맷·QA·시각·오디오 읽기·오인식 사전) |
| G4 subtitle | 표본 31자막 생성 → 4포맷 → 자막 QA 통과, 겹친 자막은 반려되는지까지 |
| G5 koasr | 초기 사전 유효(100항목) · 오인식 6종이 0이 됨 · 타임코드 동일 · 리포트 · QA 통과 |
| G6 docs | 페이지 규칙 + demo.json 정합(SRT 실제 출력 포함) |
| G7 secrets | 평문 키·토큰 0건 |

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
