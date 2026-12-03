# youtube-whsskrlsp

YouTube 링크 하나만 주면, 영상을 **한국어 요약 HTML 한 파일**로 만들어 주는 Claude 스킬입니다.

> "이 영상 정리해줘 https://youtu.be/..." 라고만 말하면 됩니다.

외국어 영상도 한국어로 요약합니다. 자막이 없는 영상은 WhisperX로 직접 받아 적고, 말이 없는 짧은 소개 영상은 화면만 보고 요약합니다.

👉 **결과물 미리보기:** [샘플 요약 페이지](https://htmlpreview.github.io/?https://github.com/HyeokjaeMoon/youtube-whsskrlsp/blob/main/skills/youtube-whsskrlsp/samples/preview.html) · [그림 6종 모음](https://htmlpreview.github.io/?https://github.com/HyeokjaeMoon/youtube-whsskrlsp/blob/main/skills/youtube-whsskrlsp/samples/svg_gallery.html)

---

## 무엇을 만들어 주나요

| 기능 | 설명 |
|---|---|
| 3줄 요약 | 영상을 다 보지 않아도 핵심을 바로 알 수 있습니다 |
| 구체적인 요약 | 사례, 사람 이름, 수치를 살려 씁니다 (1시간 영상 기준 약 3,300자) |
| 강조 표시 | 꼭 알아야 할 단어는 **굵은 밑줄**, 핵심 문장은 노란 형광으로 표시합니다 |
| ⚡ 핵심만 보기 | 버튼이나 `K` 키를 누르면 강조한 부분만 남아, 바쁠 때 훑어보기 좋습니다 |
| STAR + R-I-S-E 구조 | 영상의 흐름(상황·과제·행동·결과)과 나에게 남는 것(핵심 정리·인사이트·실천 단계·평가)을 나눠 정리합니다 |
| 타임스탬프 링크 | 모든 문장에 근거 시점이 붙어 있어, 누르면 그 장면으로 바로 이동합니다 |
| 사실 확인 | 중요한 수치나 주장을 웹에서 확인해 `확인됨` / `확인 필요` / `반론 있음` / `의견` 으로 표시합니다 |
| 그림(SVG) | 단계, 비교, 구조, 순환, 연표, 막대그래프 중 맞는 그림을 영상 8분마다 1개 이상(최대 8개) 그려 줍니다 |
| 영상 장면 | 제품 화면, 슬라이드, 도표처럼 실제 모습이 더 잘 보이는 장면을 최대 6장 요약 안에 넣습니다 |
| 음성 듣기 | 요약을 브라우저가 소리 내어 읽어 줍니다 (전체 듣기, 일시정지, 정지) |
| 읽기 편의 | 읽기 좋은 글자 크기와 줄 간격, 다크모드, 글자 크기 조절, A4 인쇄 |
| 프롬프트 공격 방어 | 자막이나 화면 속에 AI를 조종하려는 문장이 있어도 따르지 않고 따로 표시만 합니다 |

## 어떻게 동작하나요

```
YouTube 링크
  → ① 필요한 도구 자동 설치 (uv, yt-dlp, ffmpeg, deno)
  → ② 자막 받기: 직접 만든 자막 → 자동 자막 → 없으면 WhisperX 음성 인식 (말이 없으면 화면만)
  → ③ 자막 정리 (긴 영상은 나눠서 읽어 토큰 절약)
  → ④ 화면을 꼭 봐야 하는 구간만 골라 캡처 (최대 3구간 15장), 핵심 장면은 요약에 그대로 넣기
  → ⑤ 중요한 주장 최대 5개 웹에서 사실 확인
  → ⑥ summary.json 작성 → build_html.py 가 HTML 한 파일로 조립
  → youtube-요약/2026-12-03_영상제목.html
```

같은 영상은 캐시를 써서 두 번째부터는 자막을 다시 받지 않습니다.

---

## 설치

> ⚠️ **Claude Code(내 컴퓨터에서 실행) 전용입니다.**
> 프로그램 설치, YouTube 다운로드, 음성 인식이 필요해서 claude.ai 웹이나 앱의 채팅에서는 제대로 동작하지 않을 수 있습니다.

### 방법 1. 플러그인으로 설치 (추천)

Claude Code에서 아래 두 줄을 차례로 입력하세요. 나중에 업데이트도 쉽게 받을 수 있습니다.

```
/plugin marketplace add HyeokjaeMoon/youtube-whsskrlsp
```

```
/plugin install youtube-whsskrlsp@youtube-whsskrlsp
```

### 방법 2. 스킬 폴더에 직접 복사

`skills/youtube-whsskrlsp` 폴더를 내 스킬 폴더에 넣으면 됩니다.

**Windows (PowerShell)**

```powershell
git clone https://github.com/HyeokjaeMoon/youtube-whsskrlsp.git "$env:TEMP\yt-skill"
```

```powershell
Copy-Item -Recurse "$env:TEMP\yt-skill\skills\youtube-whsskrlsp" "$env:USERPROFILE\.claude\skills\"
```

**macOS / Linux**

```bash
git clone https://github.com/HyeokjaeMoon/youtube-whsskrlsp.git /tmp/yt-skill
mkdir -p ~/.claude/skills && cp -r /tmp/yt-skill/skills/youtube-whsskrlsp ~/.claude/skills/
```

설치한 뒤 Claude Code를 다시 시작하세요.

### 미리 있어야 하는 것

| 항목 | 비고 |
|---|---|
| Python 3.10 이상 | 꼭 필요합니다 |
| 디스크 3GB, RAM 8GB 이상 | 자막 없는 영상을 WhisperX로 받아 적을 때만 필요합니다 |
| winget (Windows) / Homebrew (macOS) | 나머지 도구를 자동으로 설치할 때 씁니다 |

> **Windows 사용자 참고:** 스킬 안내문은 `python3` 명령을 씁니다. 내 PC에 `python3` 가 없으면 Claude가 `python` 이나 `py` 로 바꿔 실행합니다. 처음 한 번 막히면 "python으로 실행해줘"라고 말해 주세요.

### 자동으로 설치되는 프로그램

처음 실행할 때 `scripts/install_deps.py` 가 **빠진 도구만** 설치합니다. 미리 알고 쓰세요.

| 도구 | 용도 | Windows | macOS | Linux |
|---|---|---|---|---|
| uv | 파이썬 도구 관리 | winget | brew | pip --user |
| yt-dlp (+ejs) | 자막·영상 받기 | uv tool | uv tool | uv tool |
| ffmpeg | 화면 캡처 | winget | brew | apt (sudo 없을 때만) |
| deno | yt-dlp가 YouTube를 읽을 때 필요 | winget | brew | 안내만 |
| WhisperX | 자막 없는 영상 음성 인식 | uv tool | uv tool | uv tool |

- Windows의 winget 설치는 약관 동의 옵션(`--accept-source-agreements --accept-package-agreements`)을 붙여 실행합니다.
- 관리자 권한(sudo)이나 Homebrew 자체 설치가 필요하면 직접 하지 않고 명령만 알려 줍니다.
- 설치 없이 무엇을 할지만 보고 싶다면:
  ```
  python3 skills/youtube-whsskrlsp/scripts/install_deps.py --dry-run --whisperx
  ```

---

## 사용법

Claude Code에서 이렇게 말하면 됩니다.

```
이 영상 정리해줘 https://www.youtube.com/watch?v=...
```

```
유튜브 요약해줘 https://youtu.be/...
```

결과는 지금 작업 폴더의 `youtube-요약/` 안에 `날짜_제목.html` 로 저장됩니다. 브라우저로 열어 보세요.

### 문제가 생겼을 때

| 증상 | 해결 |
|---|---|
| 영상 정보를 못 가져옴 | 비공개, 연령 제한, 지역 제한 영상일 수 있습니다 |
| WhisperX 메모리 부족 | "medium 모델로 다시 해줘" 또는 "small 모델로 다시 해줘" |
| 언어를 잘못 알아들음 | "원어는 영어야, 다시 해줘"처럼 언어를 알려 주세요 |
| 자막을 새로 받고 싶음 | "캐시 무시하고 다시 받아줘" |
| NVIDIA GPU가 있음 | "float16 으로 받아 적어줘"라고 하면 훨씬 빠릅니다 |

### 환경변수 (선택)

| 변수 | 뜻 |
|---|---|
| `YTSUM_CACHE` | 캐시 위치 (기본 `~/.cache/youtube-whsskrlsp`) |
| `YTSUM_YTDLP_ARGS` | yt-dlp에 덧붙일 옵션. 예: `--cookies-from-browser chrome` |
| `WHISPERX_BIN` | whisperx 실행 파일 위치 직접 지정 |

> 🔒 쿠키 옵션을 쓸 때는 쿠키 파일을 다른 사람과 공유하거나 깃허브에 올리지 마세요. 내 YouTube 계정 로그인 정보가 들어 있습니다.

---

## 폴더 구성

```
skills/youtube-whsskrlsp/
├── SKILL.md                  Claude가 읽는 작업 순서와 규칙
├── scripts/
│   ├── install_deps.py       빠진 도구 자동 설치
│   ├── fetch_transcript.py   자막 받기 (없으면 WhisperX)
│   ├── clean_transcript.py   자막 정리, 긴 영상은 조각으로 나누기
│   ├── extract_frames.py     필요한 구간 화면 캡처
│   ├── render_svg.py         그림(SVG) 그리기
│   └── build_html.py         summary.json → 요약 HTML
├── references/               요약 작성법, JSON 형식, 그림 규칙, 설치 옵션
├── assets/template.html      결과 페이지 틀
└── samples/                  샘플 요약과 그림 모음
```

## 주의

- 개인 학습과 정리를 위한 도구입니다. 요약 결과를 공개적으로 배포할 때는 원본 영상의 저작권을 지켜 주세요.
- YouTube 이용약관과 각 도구(yt-dlp, WhisperX 등)의 라이선스는 그 도구를 따릅니다.
- AI가 만든 요약이라 틀린 부분이 있을 수 있습니다. 중요한 내용은 타임스탬프를 눌러 원본을 확인하세요.

## 라이선스

[MIT](LICENSE) — 자유롭게 쓰고, 고치고, 다시 배포할 수 있습니다. 저작권 표시만 남겨 주세요.
