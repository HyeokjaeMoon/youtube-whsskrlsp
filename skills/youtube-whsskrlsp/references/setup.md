# 설치와 옵션

## 자동 설치
스킬이 시작할 때 `scripts/install_deps.py` 를 실행해 빠진 도구를 설치한다.
| 도구 | macOS | Windows | Linux |
|---|---|---|---|
| uv | brew | winget | pipx 또는 pip --user |
| yt-dlp (+ejs) | uv tool | uv tool | uv tool |
| ffmpeg | brew | winget | sudo 없이 가능할 때만 apt |
| JS 런타임 | brew deno (Node 22 이상이 있으면 그것을 사용) | winget deno | 안내만 |
| WhisperX | uv tool, Python 3.12 (자막 없는 영상을 처음 만났을 때만) | 같음 | 같음 |

- 2025.11.12 버전부터 yt-dlp 로 YouTube 를 쓰려면 JS 런타임과 yt-dlp-ejs 가 필요하다. `yt-dlp[default]` 로 설치해 ejs 를 함께 넣는다.
- Homebrew 자체와 sudo 가 필요한 설치는 하지 않는다. 필요하면 명령을 안내하고 멈춘다.
- Windows 의 winget 설치는 원본 및 패키지 약관 동의 옵션을 붙여 실행한다.
- 실행 파일 위치와 옵션은 `~/.cache/youtube-whsskrlsp/config.json` 에 저장된다.
- 계획만 보려면 `python3 scripts/install_deps.py --dry-run --whisperx`

## WhisperX 옵션 (fetch_transcript.py)
| 상황 | 옵션 |
|---|---|
| Mac, CPU (기본값) | `--compute-type int8` |
| NVIDIA GPU | `--compute-type float16` |
| 메모리 부족 | `--whisper-model medium` 또는 `small` |
| 언어 감지가 틀림 | `--lang ko` 처럼 원어 지정 |
| 자막이 있어도 음성 인식 | `--force-whisper` |

- 디스크 3GB 이상, RAM 8GB 이상 권장. 첫 실행 때 모델을 내려받는다.
- 1시간 영상을 CPU 에서 large-v3 로 받아 적으면 수십 분 걸릴 수 있다.

## 환경변수
| 변수 | 뜻 |
|---|---|
| YTSUM_CACHE | 캐시 위치 (기본 `~/.cache/youtube-whsskrlsp`) |
| YTSUM_YTDLP_ARGS | yt-dlp 에 덧붙일 옵션 (예: 쿠키 `--cookies-from-browser chrome`) |
| WHISPERX_BIN | whisperx 실행 파일 위치를 직접 지정 |

## 캐시
- `<video_id>/` 안에 info.json, transcript.md, chunks/, meta.partial.json, visual_candidates.json, security_candidates.json, frames/, summary.json
- 같은 영상은 자막을 다시 받지 않는다. 새로 받으려면 `--refresh`
