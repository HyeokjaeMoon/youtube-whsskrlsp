#!/usr/bin/env python3
"""YouTube 자막 수집기 (yt-dlp + WhisperX).

사용법:
  python3 fetch_transcript.py URL [--lang en] [--refresh] [--force-whisper]
                              [--whisper-model large-v3] [--compute-type int8]

순서:
  1. 캐시 확인: ~/.cache/youtube-whsskrlsp/<video_id>/transcript.md 가 있으면 바로 끝낸다
  2. 메타데이터(제목, 길이, 챕터, 자막 목록)만 받는다 (영상은 받지 않음)
  3. 수동 자막(원어) -> 자동 자막(원어) -> WhisperX 순서로 자막을 확보한다
  4. clean_transcript.py 로 정리해 transcript.md 와 meta.partial.json 을 만든다

빠진 도구(yt-dlp, WhisperX 등)는 install_deps.py 로 자동 설치한다.
종료 코드: 0 성공, 2 yt-dlp 설치 실패, 3 자막 없음 + WhisperX 설치 실패, 4 다운로드 실패
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import glob
import json
import os
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import install_deps as deps  # noqa: E402

CACHE_ROOT = deps.CACHE_ROOT
ID_RE = re.compile(r"(?:v=|youtu\.be/|shorts/|embed/|live/)([A-Za-z0-9_-]{11})")


def log(msg):
    print(msg, flush=True)


def video_id(url):
    if re.fullmatch(r"[A-Za-z0-9_-]{11}", url):
        return url
    m = ID_RE.search(url)
    if not m:
        sys.exit(f"오류: YouTube 영상 ID를 찾지 못했습니다: {url}")
    return m.group(1)


def auto_install(*flags):
    log("필요한 도구가 없어 자동 설치를 시작합니다.")
    subprocess.run([sys.executable, str(HERE / "install_deps.py"), *flags])


def ytdlp_cmd():
    exe = deps.which("yt-dlp", "yt_dlp_bin")
    if not exe or deps.ytdlp_version(exe) < deps.MIN_YTDLP:
        auto_install()
        exe = deps.load_config().get("yt_dlp_bin") or deps.which("yt-dlp")
    if not exe:
        log("오류: yt-dlp 설치에 실패했습니다. install_deps.py 출력의 안내를 따르세요.")
        sys.exit(2)
    cfg = deps.load_config()
    extra = os.environ.get("YTSUM_YTDLP_ARGS", "").split() + cfg.get("ytdlp_extra", [])
    if cfg.get("js_runtime") == "node":
        extra += ["--js-runtimes", "node"]
    return [exe, "--encoding", "utf-8", "--no-playlist", "--no-warnings"] + extra


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)


def lang_match(key, lang):
    return bool(lang) and (key == lang or key.split("-")[0] == lang.split("-")[0])


def choose_track(info, want_lang=None):
    """(kind, lang) 반환. kind는 manual | auto | None."""
    orig = want_lang or info.get("language")
    manual = {k: v for k, v in (info.get("subtitles") or {}).items() if k != "live_chat"}
    auto = info.get("automatic_captions") or {}

    if manual:
        for k in manual:
            if lang_match(k, orig):
                return "manual", k
        if not orig:
            return "manual", next(iter(manual))
    # 자동 자막: 원어 트랙만 쓴다 (자동 번역 트랙은 품질이 낮다)
    for k in auto:
        if k.endswith("-orig") and (not orig or lang_match(k[:-5], orig)):
            return "auto", k
    for k in auto:
        if k == orig:
            return "auto", k
    if manual:  # 원어 수동 자막은 없지만 다른 언어 수동 자막이 있으면 그것이라도 쓴다
        pref = [k for k in manual if k.startswith("ko")] or list(manual)
        return "manual", pref[0]
    return None, orig


def trim_info(info, url):
    return {
        "id": info.get("id"),
        "url": info.get("webpage_url") or url,
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "duration": info.get("duration"),
        "upload_date": info.get("upload_date"),
        "language": info.get("language"),
        "chapters": [{"start": c.get("start_time", 0), "title": c.get("title", "")}
                     for c in (info.get("chapters") or [])],
    }


def get_subs(yt, url, outdir, kind, lang):
    for f in glob.glob(str(outdir / "subs.*.vtt")):
        os.remove(f)
    flag = "--write-subs" if kind == "manual" else "--write-auto-subs"
    r = run(yt + ["--skip-download", flag, "--sub-langs", lang, "--sub-format", "vtt",
                  "-o", str(outdir / "subs.%(ext)s"), url])
    files = glob.glob(str(outdir / "subs.*.vtt"))
    if r.returncode != 0 or not files:
        log("자막 다운로드 실패: " + (r.stderr.strip().splitlines() or ["원인 불명"])[-1])
        return None
    return Path(files[0])


def whisperx_bin():
    b = os.environ.get("WHISPERX_BIN") or deps.which("whisperx", "whisperx_bin")
    if not b:
        auto_install("--whisperx")
        b = deps.load_config().get("whisperx_bin") or deps.which("whisperx")
    return b


def run_whisperx(yt, url, outdir, lang, model, compute_type):
    wx = whisperx_bin()
    if not wx:
        log("오류: 자막이 없는데 WhisperX 자동 설치에 실패했습니다. install_deps.py 출력의 안내를 따르세요.")
        sys.exit(3)
    audio = outdir / "audio.wav"
    log("자막이 없어 오디오를 받아 WhisperX로 받아 적습니다. 1시간 영상은 CPU에서 수십 분 걸릴 수 있습니다.")
    r = run(yt + ["-f", "bestaudio/best", "-x", "--audio-format", "wav",
                  "--postprocessor-args", "ffmpeg:-ac 1 -ar 16000",
                  "-o", str(outdir / "audio.%(ext)s"), url])
    if r.returncode != 0 or not audio.exists():
        log("오디오 다운로드 실패: " + (r.stderr.strip().splitlines() or ["원인 불명"])[-1])
        sys.exit(4)
    cmd = [wx, str(audio), "--model", model, "--compute_type", compute_type,
           "--output_format", "json", "--output_dir", str(outdir), "--verbose", "False"]
    if lang:
        cmd += ["--language", lang.split("-")[0]]
    r = subprocess.run(cmd)
    out = outdir / "audio.json"
    try:
        audio.unlink()  # 용량 절약: 받아 적은 뒤 오디오는 지운다
    except OSError:
        pass
    if r.returncode != 0 or not out.exists():
        log("WhisperX 실행 실패. 메모리가 부족하면 --whisper-model medium 또는 small 로 다시 시도하세요.")
        sys.exit(4)
    target = outdir / "whisperx.json"
    out.replace(target)
    return target


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("--lang", help="원어 코드(자동 감지가 틀릴 때만)")
    ap.add_argument("--refresh", action="store_true", help="캐시를 무시하고 다시 받기")
    ap.add_argument("--force-whisper", action="store_true", help="자막이 있어도 WhisperX 사용")
    ap.add_argument("--whisper-model", default="large-v3")
    ap.add_argument("--compute-type", default="int8", help="CPU/macOS는 int8, NVIDIA GPU는 float16")
    a = ap.parse_args()

    vid = video_id(a.url)
    outdir = CACHE_ROOT / vid
    outdir.mkdir(parents=True, exist_ok=True)
    tr = outdir / "transcript.md"
    if tr.exists() and not a.refresh:
        log(f"캐시 사용: {tr}")
        log(f"메타: {outdir / 'meta.partial.json'}")
        return 0

    yt = ytdlp_cmd()
    url = f"https://www.youtube.com/watch?v={vid}"
    log("1/3 메타데이터 확인")
    r = run(yt + ["--dump-single-json", "--skip-download", url])
    if r.returncode != 0 and "--remote-components" not in yt:
        log("재시도: YouTube 해석 스크립트(ejs)를 GitHub에서 받아 다시 시도합니다.")
        rc = ["--remote-components", "ejs:github"]
        r = run(yt + rc + ["--dump-single-json", "--skip-download", url])
        if r.returncode == 0:
            cfg = deps.load_config()
            cfg["ytdlp_extra"] = cfg.get("ytdlp_extra", []) + rc
            deps.save_config(cfg)
            yt = yt + rc
    if r.returncode != 0:
        log("메타데이터 실패: " + (r.stderr.strip().splitlines() or ["원인 불명"])[-1])
        log("영상이 비공개/연령 제한이거나 네트워크 문제일 수 있습니다. python3 scripts/install_deps.py 로 도구 상태를 확인하세요.")
        return 4
    info = json.loads(r.stdout)
    (outdir / "info.json").write_text(json.dumps(trim_info(info, url), ensure_ascii=False, indent=1), encoding="utf-8")

    log("2/3 자막 확보")
    kind, lang = (None, a.lang or info.get("language")) if a.force_whisper else choose_track(info, a.lang)
    src = {"source": None, "lang": lang, "file": None, "whisper_model": None}
    if kind:
        f = get_subs(yt, url, outdir, kind, lang)
        if f:
            src.update(source=kind, file=f.name, lang=lang.replace("-orig", ""))
    if not src["source"]:
        f = run_whisperx(yt, url, outdir, lang, a.whisper_model, a.compute_type)
        src.update(source="whisper", file=f.name, whisper_model=a.whisper_model)
    (outdir / "source.json").write_text(json.dumps(src, ensure_ascii=False), encoding="utf-8")
    log(f"자막 출처: {src['source']} ({src['lang'] or '언어 자동 감지'})")

    log("3/3 자막 정리")
    r = subprocess.run([sys.executable, str(HERE / "clean_transcript.py"), str(outdir)])
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
