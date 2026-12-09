---
name: ko-asr-fix
description: 한국어 Whisper(faster-whisper) 오인식 누적 사전 ko-asr-dict으로 SRT·VTT 자막을 보정하고, 새 오인식을 사전에 쌓아 다음 영상부터 자동으로 고친다. "한글 오인식", "자막 오타 보정", "Whisper가 이상하게 받아썼어", "오인식 사전" 요청에 사용한다.
---

# ko-asr-fix — 한국어 오인식 누적 사전

Whisper는 같은 영상에서 같은 말을 같은 방식으로 틀린다. 사람이 매번 고치는 대신
**한 번 찾은 오인식을 사전에 적고, 다음 영상은 기계가 먼저 고친다.** 고친 내역은
전부 리포트로 남기므로 "왜 이 단어가 바뀌었나"를 되짚을 수 있다.

## 1. 보정 (항상 이 순서)

```bash
# 설치 없이 저장소에서
python3 scripts/ko_asr_fix.py "강의.srt"                 # 강의.fixed.srt + .ko-fix.json/.md
python3 scripts/ko_asr_fix.py "강의.vtt" -o "강의_고침.vtt" --learn-hits
python3 scripts/ko_asr_fix.py "강의.srt" --dry-run --suggest   # 먼저 무엇이 바뀔지 본다

# pip 설치 시
subtitle-fix "강의.srt" --suggest
subtitle-gen "강의.mp4"          # 생성 단계에서 자동 보정 (기본 켬)
```

- **타임코드·자막 번호는 바이트 그대로** 넘어간다. 보정은 본문만 건드린다 → 영상 동기 안 흔들림.
- 원본을 덮어쓰지 않는다. 같은 경로를 주면 `.bak`이 남는다.
- UTF-8(BOM 포함)·CP949(윈도우 옛 메모장)를 읽고 **항상 UTF-8/LF**로 쓴다.
- 위험한 규칙(`risk: medium`)이 걸린 자료는 `--max-risk low`로 보수적으로 돌린다.

## 2. 새 오인식 찾기 → 사전에 추가

```bash
python3 scripts/ko_dict.py suggest "강의.fixed.srt"        # 후보 두 종류를 찾는다
python3 scripts/ko_dict.py add "데시보드" "대시보드" --domain IT --note "ㅐ/ㅔ 혼동"
python3 scripts/ko_dict.py add "기업" "기억" --context "장기" --risk medium   # 문맥 있을 때만
python3 scripts/ko_dict.py guard "국가기록원" --variants "국가 기록원,국립 기록원"
python3 scripts/ko_dict.py validate                        # 중복·충돌·위험 검사
```

`ko-dict suggest`가 보는 신호는 두 가지다.

| 신호 | 뜻 | 예 |
|---|---|---|
| `mixed` | 한 낱말에 한글+영문이 섞임 | `드RAG` → `드래그` |
| `near` | 사전 표기와 한 글자 차이 | `대시보두` → `대시보드` (조사는 떼고 비교) |

사전 운영 규칙:

1. **오인식은 실제로 본 것만 넣는다.** 상상한 오타를 넣으면 진짜 단어를 망친다(`ko-dict disable`).
2. **1글자 규칙은 만들지 않는다.** `validate`가 경고한다.
3. **고유명사·기관명은 규칙이 아니라 보호어(guard)로.** 보호어 안은 어떤 규칙도 못 들어간다.
4. **문맥이 필요한 규칙은 `--context`로 좁힌다.** `장기기업`처럼 양쪽 해석이 가능한 말.
5. 한 번 넣은 규칙은 `hits`로 성과를 본다: `ko-dict stats`.

## 3. 두 번 이상 나오면 자동화

`subtitle-gen`은 한국어 인식 뒤에 사전을 자동으로 통과시킨다(`--no-fix-ko`로 끔).
그래서 **한 번 사전에 넣은 오류는 다시 손대지 않는다.** 리포트는 `<출력>.ko-fix.json`에 남고,
`ko-dict learn <리포트>`로 적중 수를 사전에 누적한다.

## 4. 이 스킬이 하지 않는 것

| 다른 도구 | 역할 |
|---|---|
| `scripts/subtitle_qa.py` | 규격(초당 글자·줄 길이·겹침·BOM) — **오타는 못 잡는다** |
| captioncheck (정적 페이지) | 사람이 붙여 넣은 자막의 규격 점검 — 사전 보정은 이쪽 |
| Spellbook (정적 페이지) | 옛 표기(Joseon·Chosen·Corea)조사 — 기록 연구용. **ASR 사전이 아니다** |

보정 후에는 반드시 `subtitle_qa.py`를 돌린다. 보정이 줄 길이를 늘려 R3를 넘길 수 있다.

## 실패했을 때

| 증상 | 원인 | 조치 |
|---|---|---|
| `사전 파일을 찾을 수 없습니다` | 경로 오타·패키지 미설치 | `ko-dict path`로 찾는 순서 확인, `--dict`로 지정 |
| 바른 단어가 오히려 바뀜 | 과보정 | `ko-dict disable "<틀린표기>"` 후 `validate` |
| 아무것도 안 바뀜 | 경계 조건(앞 글자가 한글) 또는 `risk` 초과 | `--dry-run --max-risk high`로 확인 |
| 윈도우 콘솔에서 `→` 깨짐 | CP949 콘솔 | 출력은 UTF-8로 재설정되어 있음. `--json` 사용 권장 |
