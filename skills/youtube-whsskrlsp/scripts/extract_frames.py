#!/usr/bin/env python3
"""화면이 필요한 구간만 골라 프레임을 뽑는다 (토큰 절약형).

사용법:
  python3 extract_frames.py <video_id 또는 URL> --segments 120-180,900-960 [--per-seg 5] [--width 512]

동작:
  1. yt-dlp 로 지정 구간만 저화질(480p 이하)로 받는다 (영상 전체를 받지 않음)
  2. ffmpeg mpdecimate 로 거의 같은 장면을 버리고, 구간당 최대 --per-seg 장만 남긴다
  3. 폭 512px JPEG 로 저장하고, 받은 영상 조각은 지운다
  4. frames.json 에 파일과 영상 시점(초)을 기록한다

한도: 구간 최대 3개, 전체 최대 15장. 넘는 요청은 잘라서 처리한다.
결과 위치: ~/.cache/youtube-whsskrlsp/<video_id>/frames/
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
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fetch_transcript import CACHE_ROOT, video_id, ytdlp_cmd  # noqa: E402

MAX_SEGS = 3
MAX_TOTAL = 15


def parse_segments(s):
    segs = []
    for part in s.split(","):
        a, b = part.strip().split("-")
        a, b = int(float(a)), int(float(b))
        if b > a:
            segs.append((a, min(b, a + 120)))
    return segs[:MAX_SEGS]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--segments", required=True, help="시작-끝(초), 쉼표로 구분. 예: 120-180,900-960")
    ap.add_argument("--per-seg", type=int, default=5)
    ap.add_argument("--width", type=int, default=512)
    a = ap.parse_args()

    if not shutil.which("ffmpeg"):
        subprocess.run([sys.executable, str(Path(__file__).resolve().parent / "install_deps.py")])
        if not shutil.which("ffmpeg"):
            sys.exit("오류: ffmpeg 자동 설치에 실패했습니다. install_deps.py 출력의 안내를 따르세요.")
    vid = video_id(a.video)
    d = CACHE_ROOT / vid / "frames"
    if d.exists():
        shutil.rmtree(d)  # 지난 실행의 프레임은 지운다
    d.mkdir(parents=True)
    yt = ytdlp_cmd()
    url = f"https://www.youtube.com/watch?v={vid}"
    segs = parse_segments(a.segments)
    per = max(1, min(a.per_seg, MAX_TOTAL // max(1, len(segs))))
    result = []

    for start, end in segs:
        tag = f"seg_{start:05d}"
        r = subprocess.run(yt + ["-f", "bv*[height<=480]/b[height<=480]/worst",
                                 "--download-sections", f"*{start}-{end}",
                                 "-o", str(d / f"{tag}.%(ext)s"), url], capture_output=True, text=True, encoding="utf-8", errors="replace")
        clips = [f for f in glob.glob(str(d / f"{tag}.*")) if not f.endswith(".jpg")]
        if r.returncode != 0 or not clips:
            print(f"{start}-{end}초 구간 다운로드 실패: " + (r.stderr.strip().splitlines() or ["원인 불명"])[-1])
            continue
        clip = clips[0]
        dur = max(1, end - start)
        step = max(1.0, dur / per)
        vf = f"fps=1/{step:.2f},mpdecimate=hi=64*12:lo=64*5:frac=0.33,scale={a.width}:-2"
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", clip, "-vf", vf, "-fps_mode", "vfr",
                        "-frame_pts", "1", "-frames:v", str(per), "-q:v", "5", str(d / f"{tag}_%04d.jpg")])
        os.remove(clip)
        shots = sorted(glob.glob(str(d / f"{tag}_*.jpg")))
        for f in shots:
            k = int(Path(f).stem.rsplit("_", 1)[1])  # 파일 번호 = fps 필터 기준 프레임 순번
            result.append({"file": f, "ts": int(start + k * step)})
        print(f"{start}-{end}초: {len(shots)}장")

    (d / "frames.json").write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"프레임 {len(result)}장 (한도 {MAX_TOTAL}장): {d / 'frames.json'}")
    return 0 if result else 4


if __name__ == "__main__":
    sys.exit(main())
