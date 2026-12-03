#!/usr/bin/env python3
"""빠진 도구를 자동으로 설치한다. 스킬 시작 시 매번 실행해도 된다(다 있으면 바로 끝남).

사용법:
  python3 install_deps.py              기본 도구: uv, yt-dlp(+ejs), ffmpeg, JS 런타임
  python3 install_deps.py --whisperx   WhisperX 도 설치 (자막 없는 영상에서 fetch 가 자동 호출)
  python3 install_deps.py --dry-run    실제 설치 없이 계획만 출력

설치 방식
  macOS    Homebrew 로 uv, ffmpeg, deno.  yt-dlp 와 WhisperX 는 uv tool (다른 Python 과 분리)
  Windows  winget 으로 uv, ffmpeg, deno.  yt-dlp 와 WhisperX 는 uv tool
  Linux    uv 는 pipx/pip, ffmpeg 는 sudo 없이 가능할 때만 apt.  yt-dlp 와 WhisperX 는 uv tool
Homebrew 자체, sudo 가 필요한 설치는 하지 않고 사용자에게 명령을 안내한다.
찾은 실행 파일 위치는 ~/.cache/youtube-whsskrlsp/config.json 에 저장해 다른 스크립트가 쓴다.

종료 코드: 0 준비 완료, 1 사람이 직접 설치해야 하는 항목이 남음
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import json
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

CACHE_ROOT = Path(os.environ.get("YTSUM_CACHE", Path.home() / ".cache" / "youtube-whsskrlsp"))
CONFIG = CACHE_ROOT / "config.json"
MIN_YTDLP = "2025.11.12"  # 이 버전부터 YouTube 에 JS 런타임 + ejs 필요
OS = platform.system()  # Darwin | Linux | Windows
DRY = False
manual = []


def load_config():
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_config(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg, ensure_ascii=False, indent=1), encoding="utf-8")


def say(msg):
    print(msg, flush=True)


def sh(cmd, check=False):
    say("  실행: " + " ".join(cmd))
    if DRY:
        return True
    r = subprocess.run(cmd)
    if r.returncode != 0 and check:
        say(f"  실패(코드 {r.returncode})")
    return r.returncode == 0


def out(cmd):
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30)
        return (r.stdout or r.stderr).strip()
    except Exception:
        return ""


def which(name, cfg_key=None):
    cfg = load_config()
    if cfg_key and cfg.get(cfg_key) and Path(cfg[cfg_key]).exists():
        return cfg[cfg_key]
    p = shutil.which(name)
    if p:
        return p
    for d in uv_bin_dirs():
        c = Path(d) / (name + (".exe" if OS == "Windows" else ""))
        if c.exists():
            return str(c)
    return None


def uv_bin_dirs():
    dirs = [Path.home() / ".local" / "bin", Path.home() / ".cargo" / "bin"]
    uv = shutil.which("uv") or next((str(d / "uv") for d in dirs if (d / "uv").exists()), None)
    if uv:
        o = out([uv, "tool", "dir", "--bin"])
        if o and Path(o.splitlines()[-1]).exists():
            dirs.insert(0, Path(o.splitlines()[-1]))
    return dirs


# ---------------- 개별 도구 ----------------

def ensure_uv():
    uv = which("uv")
    if uv:
        return uv
    say("- uv 설치 (yt-dlp, WhisperX 를 분리된 환경에 설치하는 도구)")
    if OS == "Darwin" and shutil.which("brew"):
        sh(["brew", "install", "uv"])
    elif OS == "Windows" and shutil.which("winget"):
        sh(["winget", "install", "-e", "--id", "astral-sh.uv",
            "--accept-source-agreements", "--accept-package-agreements"])
    elif shutil.which("pipx"):
        sh(["pipx", "install", "uv"])
    else:
        sh([sys.executable, "-m", "pip", "install", "--user", "-U", "uv"])
    uv = which("uv")
    if not uv and not DRY:
        manual.append("uv: https://docs.astral.sh/uv/getting-started/installation/ 의 안내대로 설치")
    return uv or "uv"


def ytdlp_version(bin_):
    v = out([bin_, "--version"]) if bin_ else ""
    m = re.search(r"\d{4}\.\d{2}\.\d{2}", v)
    return m.group(0) if m else ""


def ensure_ytdlp(cfg):
    cur = which("yt-dlp", "yt_dlp_bin")
    ver = ytdlp_version(cur)
    if cur and ver >= MIN_YTDLP:
        say(f"- yt-dlp 있음 ({ver})")
        cfg["yt_dlp_bin"] = cur
        return
    say("- yt-dlp " + (f"업데이트 ({ver} -> 최신)" if cur else "설치") + " (YouTube 지원 구성요소 ejs 포함)")
    uv = ensure_uv()
    if not sh([uv, "tool", "install", "--upgrade", "yt-dlp[default]"]):
        sh([uv, "tool", "upgrade", "yt-dlp"])
    new = which("yt-dlp")
    for d in uv_bin_dirs():  # uv 로 깐 것을 우선 사용
        c = Path(d) / ("yt-dlp.exe" if OS == "Windows" else "yt-dlp")
        if c.exists():
            new = str(c)
            break
    if new:
        cfg["yt_dlp_bin"] = new
    elif not DRY:
        manual.append('yt-dlp: uv tool install "yt-dlp[default]"')


def ensure_ffmpeg():
    if shutil.which("ffmpeg"):
        say("- ffmpeg 있음")
        return
    say("- ffmpeg 설치")
    if OS == "Darwin":
        if shutil.which("brew"):
            sh(["brew", "install", "ffmpeg"])
        else:
            manual.append('Homebrew 설치 후 다시 실행: /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"')
    elif OS == "Windows" and shutil.which("winget"):
        sh(["winget", "install", "-e", "--id", "Gyan.FFmpeg",
            "--accept-source-agreements", "--accept-package-agreements"])
    elif OS == "Linux" and shutil.which("apt-get") and subprocess.run(["sudo", "-n", "true"], capture_output=True).returncode == 0:
        sh(["sudo", "-n", "apt-get", "install", "-y", "ffmpeg"])
    else:
        manual.append("ffmpeg: sudo apt-get install ffmpeg (또는 배포판 패키지 관리자)")


def ensure_js(cfg):
    if shutil.which("deno"):
        say("- JS 런타임 deno 있음")
        cfg.pop("js_runtime", None)
        return
    node_v = out(["node", "--version"]) if shutil.which("node") else ""
    m = re.match(r"v(\d+)", node_v)
    if m and int(m.group(1)) >= 22:
        say(f"- JS 런타임 node {node_v} 사용")
        cfg["js_runtime"] = "node"  # yt-dlp 기본은 deno 만 켜져 있어 --js-runtimes node 를 붙인다
        return
    say("- JS 런타임 deno 설치 (YouTube 접속에 필요)")
    if OS == "Darwin" and shutil.which("brew"):
        sh(["brew", "install", "deno"])
    elif OS == "Windows" and shutil.which("winget"):
        sh(["winget", "install", "-e", "--id", "DenoLand.Deno",
            "--accept-source-agreements", "--accept-package-agreements"])
    else:
        manual.append("deno: https://docs.deno.com/runtime/getting_started/installation/ (또는 Node.js 22 이상)")


def ensure_whisperx(cfg):
    cur = which("whisperx", "whisperx_bin")
    if cur:
        say("- whisperx 있음")
        cfg["whisperx_bin"] = cur
        return
    say("- WhisperX 설치 (Python 3.12 분리 환경, 디스크 약 3GB, 몇 분 걸림)")
    uv = ensure_uv()
    sh([uv, "tool", "install", "--python", "3.12", "whisperx"])
    new = which("whisperx")
    if new:
        cfg["whisperx_bin"] = new
    elif not DRY:
        manual.append("whisperx: uv tool install --python 3.12 whisperx")


def main():
    global DRY
    ap = argparse.ArgumentParser()
    ap.add_argument("--whisperx", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    DRY = a.dry_run
    say(f"도구 점검 ({OS}){' - 계획만 출력' if DRY else ''}")
    cfg = load_config()
    ensure_ffmpeg()
    ensure_js(cfg)
    ensure_ytdlp(cfg)
    if a.whisperx:
        ensure_whisperx(cfg)
    if not DRY:
        save_config(cfg)
    if manual:
        say("\n직접 설치가 필요한 항목:")
        for m in manual:
            say("  - " + m)
        return 1
    if OS == "Windows" and not DRY:
        say("참고: winget 으로 새로 설치한 도구는 새 터미널에서 인식될 수 있다. 다음 단계에서 못 찾으면 Claude Code 를 다시 시작한다.")
    say("준비 완료")
    return 0


if __name__ == "__main__":
    sys.exit(main())
