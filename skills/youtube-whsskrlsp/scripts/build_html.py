#!/usr/bin/env python3
"""summary.json + assets/template.html -> 요약 HTML 한 파일.

사용법:
  python3 build_html.py summary.json -o 요약.html

하는 일:
  1. 필수 필드와 섹션 키 검사
  2. 한국어 비율, 강조 표기, 분량 예산(1시간 = 약 3,300자), 타임스탬프 범위 검사
  3. SVG 정화(script, on* 속성, foreignObject, 외부 링크 제거)
  4. 템플릿에 JSON을 넣어 HTML 저장
문제는 경고로 출력하고, 치명적인 문제만 실패(exit 1)로 처리한다.
"""
import sys as _sys
for _s in (_sys.stdout, _sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

import argparse
import base64
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_svg import render as render_svg  # noqa: E402

SKILL_DIR = Path(__file__).resolve().parent.parent
TEMPLATE = SKILL_DIR / "assets" / "template.html"
PLACEHOLDER = "/*__SUMMARY_JSON__*/"

SECTION_ORDER = ["S", "T", "A", "R", "R2", "I", "S2", "E"]
FC_STATUS = {"confirmed", "needs_check", "disputed", "opinion"}
SOURCES = {"manual", "auto", "whisper", "frames"}  # frames: 자막·음성 인식 없이 화면만 봄
MAX_VISUALS = 8
MAX_SHOTS = 6  # 요약에 넣는 영상 프레임(스크린샷) 최대 장수
MAX_SHOT_BYTES = 400 * 1024
MIN_PER_MIN = 8  # 영상 8분마다 그림 1개 이상 권장
CHARS_PER_HOUR = 3300  # 구체적 요약 기준(33분 영상 1,854자 실례에서 환산)
PAGES_PER_HOUR = 6  # 추정치, 실측 전

HANGUL = re.compile(r"[가-힣]")
LATIN = re.compile(r"[A-Za-z]")
EM_SENT = re.compile(r"==([^=]+)==")
EM_WORD = re.compile(r"\*\*([^*]+)\*\*")


def strip_em(text: str) -> str:
    """강조 표기(==문장==, **단어**)를 떼어 낸 글자."""
    return EM_WORD.sub(r"\1", EM_SENT.sub(r"\1", text or ""))


def korean_ok(text: str) -> bool:
    """글자 중 한글이 충분히 많은지. 괄호 속 영어 원어는 빼고 센다."""
    t = re.sub(r"\([^)]*\)", "", strip_em(text))
    h, l = len(HANGUL.findall(t)), len(LATIN.findall(t))
    if h + l == 0:
        return True
    return h / (h + l) >= 0.6


def sanitize_svg(svg: str) -> str:
    s = svg.strip()
    s = re.sub(r"<\?xml[^>]*>", "", s)
    s = re.sub(r"<!DOCTYPE[^>]*>", "", s, flags=re.I)
    s = re.sub(r"<script\b.*?</script\s*>", "", s, flags=re.I | re.S)
    s = re.sub(r"<script\b[^>]*/>", "", s, flags=re.I)
    s = re.sub(r"<foreignObject\b.*?</foreignObject\s*>", "", s, flags=re.I | re.S)
    s = re.sub(r"\son[a-z]+\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s, flags=re.I)
    s = re.sub(r"\s(?:xlink:)?href\s*=\s*(\"(?!#)[^\"]*\"|'(?!#)[^']*')", "", s, flags=re.I)
    s = re.sub(r"<(iframe|object|embed|image)\b[^>]*>", "", s, flags=re.I)
    if not s.lower().startswith("<svg"):
        raise ValueError("SVG가 <svg로 시작하지 않습니다")
    return s


def as_list(x):
    if not x:
        return []
    return x if isinstance(x, list) else [x]


def embed_frame(base: Path, rel: str) -> str:
    """CACHE 안의 프레임 이미지를 data URI 로 바꾼다. CACHE 밖 경로, jpg/png 외 형식, 큰 파일은 거부한다."""
    p = (base / rel).resolve()
    if base not in p.parents:
        raise ValueError(f"프레임은 summary.json 폴더 안에 있어야 합니다: {rel}")
    ext = p.suffix.lower()
    mime = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}.get(ext)
    if not mime:
        raise ValueError(f"프레임은 jpg 또는 png 만 넣을 수 있습니다: {rel}")
    if not p.is_file():
        raise ValueError(f"프레임 파일이 없습니다: {rel}")
    raw = p.read_bytes()
    if len(raw) > MAX_SHOT_BYTES:
        raise ValueError(f"프레임이 너무 큽니다({len(raw) // 1024}KB > {MAX_SHOT_BYTES // 1024}KB): {rel}")
    return f"data:{mime};base64," + base64.b64encode(raw).decode("ascii")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("summary")
    ap.add_argument("-o", "--out", required=True)
    ap.add_argument("--template", default=str(TEMPLATE))
    ap.add_argument("--check-pages", action="store_true", help="Chrome으로 A4 인쇄 쪽수 실측(playwright 필요)")
    a = ap.parse_args()

    data = json.loads(Path(a.summary).read_text(encoding="utf-8"))
    errors, warns = [], []

    meta = data.get("meta", {})
    for k in ("video_id", "title", "duration_sec", "transcript_source"):
        if not meta.get(k):
            errors.append(f"meta.{k} 없음")
    if meta.get("transcript_source") and meta["transcript_source"] not in SOURCES:
        errors.append(f"meta.transcript_source 값 오류: {meta['transcript_source']}")
    dur = float(meta.get("duration_sec") or 0)

    secs = data.get("sections", [])
    keys = [s.get("key") for s in secs]
    missing = [k for k in SECTION_ORDER if k not in keys]
    if missing:
        errors.append(f"빠진 섹션: {', '.join(missing)}")
    unknown = [k for k in keys if k not in SECTION_ORDER]
    if unknown:
        errors.append(f"알 수 없는 섹션 키: {', '.join(map(str, unknown))}")
    secs.sort(key=lambda s: SECTION_ORDER.index(s["key"]) if s.get("key") in SECTION_ORDER else 99)

    fc_ids = {f.get("id") for f in data.get("fact_checks", [])}
    vis_ids = {v.get("id") for v in data.get("visuals", [])}

    def check_ts(ts, where):
        for t in ts or []:
            if not isinstance(t, (int, float)) or t < 0 or (dur and t > dur):
                warns.append(f"{where}: 타임스탬프 {t}가 영상 길이({int(dur)}초)를 벗어남")

    em_total = [0]

    def check_em(raw, where):
        if raw.count("==") % 2 or raw.count("**") % 2:
            warns.append(f"{where}: 강조 기호(== 또는 **)가 짝이 맞지 않음")
        sents, words = EM_SENT.findall(raw), EM_WORD.findall(raw)
        em_total[0] += len(sents) + len(words)
        if len(sents) > 1:
            warns.append(f"{where}: 핵심 문장 강조는 항목당 1개까지")
        if len(words) > 3:
            warns.append(f"{where}: 핵심 단어 강조는 항목당 3개까지")
        plain = strip_em(raw)
        if plain and sum(map(len, sents)) > len(plain) * 0.7:
            warns.append(f"{where}: 형광 강조가 문장 대부분을 덮음")

    body_chars = 0
    texts = list(data.get("tldr", []))
    for s in secs:
        texts.append(s.get("title", ""))
        for i, it in enumerate(s.get("items", [])):
            raw = it.get("text", "")
            texts.append(raw)
            body_chars += len(strip_em(raw))
            where = f"{s.get('key')}[{i}]"
            check_em(raw, where)
            check_ts(it.get("ts"), where)
            if not it.get("ts"):
                warns.append(f"{where}: 타임스탬프 없음")
            if it.get("fc") and it["fc"] not in fc_ids:
                warns.append(f"{where}: fact_checks에 없는 id {it['fc']}")
            for vid in as_list(it.get("visual")):
                if vid not in vis_ids:
                    warns.append(f"{where}: visuals에 없는 id {vid}")
    body_chars += sum(len(strip_em(t)) for t in data.get("tldr", []))
    if em_total[0] == 0:
        warns.append("강조 없음: 핵심 단어(**단어**)와 핵심 문장(==문장==)을 표시하세요")

    for f in data.get("fact_checks", []):
        texts += [f.get("claim", ""), f.get("note", "")]
        check_ts(f.get("ts"), f"fact_check {f.get('id')}")
        if f.get("status") not in FC_STATUS:
            warns.append(f"fact_check {f.get('id')}: status 값 오류 -> needs_check로 표시됨")
        for src in f.get("sources", []):
            if not re.match(r"^https?://", src.get("url", "")):
                warns.append(f"fact_check {f.get('id')}: http(s)가 아닌 출처 URL은 표시하지 않음")

    for t in texts:
        if t and not korean_ok(t):
            warns.append(f"한국어 비율 낮음: {t[:40]}")

    visuals = data.get("visuals", [])
    shots = [v for v in visuals if v.get("frame")]
    drawings = [v for v in visuals if not v.get("frame")]
    if len(drawings) > MAX_VISUALS:
        warns.append(f"그림 {len(drawings)}개 (권장 최대 {MAX_VISUALS}개)")
    if len(shots) > MAX_SHOTS:
        warns.append(f"영상 프레임 {len(shots)}장 (권장 최대 {MAX_SHOTS}장)")
    want = min(MAX_VISUALS, max(2, round((dur / 60 if dur else 60) / MIN_PER_MIN)))
    if len(visuals) < want:
        warns.append(f"시각자료 부족: {len(visuals)}개 / 권장 {want}개 이상")
    base = Path(a.summary).resolve().parent
    for v in visuals:
        texts.append(v.get("caption", ""))
        check_ts(v.get("ts"), f"visual {v.get('id')}")
        if v.get("frame"):
            try:
                v["img"] = embed_frame(base, v.pop("frame"))
                v.pop("svg", None)
                v.pop("spec", None)
            except ValueError as e:
                errors.append(f"visual {v.get('id')}: {e}")
            continue
        try:
            if v.get("spec") and not v.get("svg"):
                v["svg"] = render_svg(v["spec"], uid=str(v.get("id", "v")))
            v.pop("spec", None)
            v["svg"] = sanitize_svg(v.get("svg", ""))
        except (ValueError, KeyError, TypeError) as e:
            errors.append(f"visual {v.get('id')}: {e}")

    minutes = dur / 60 if dur else 60
    budget = int(min(5000, max(1200, CHARS_PER_HOUR * minutes / 60)))
    if body_chars > budget * 1.15:
        warns.append(f"분량 초과: 본문 {body_chars}자 / 예산 {budget}자")

    print(f"본문 {body_chars}자 / 예산 {budget}자, 섹션 {len(secs)}개, 시각자료 {len(visuals)}개, 사실 확인 {len(fc_ids)}개")
    for w in warns:
        print("경고:", w)
    if errors:
        for e in errors:
            print("오류:", e, file=sys.stderr)
        return 1

    payload = json.dumps(data, ensure_ascii=False)
    # <script> 안에서 태그가 닫히지 않도록 이스케이프
    payload = payload.replace("<", "\\u003c")
    html = Path(a.template).read_text(encoding="utf-8")
    if PLACEHOLDER not in html:
        print("오류: 템플릿에 자리표시자가 없습니다", file=sys.stderr)
        return 1
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(html.replace(PLACEHOLDER, payload), encoding="utf-8")
    print("저장:", a.out)
    if a.check_pages:
        target = max(1, round(PAGES_PER_HOUR * minutes / 60))
        n = count_pages(Path(a.out).resolve())
        if n is None:
            print("쪽수 확인 건너뜀: playwright 또는 Chrome이 없습니다")
        else:
            print(f"A4 인쇄 {n}쪽 / 목표 {target}쪽" + (" -> 분량을 줄이세요" if n > target else ""))
    return 0


def count_pages(html_path):
    try:
        import tempfile
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            try:
                b = p.chromium.launch()
            except Exception:
                b = p.chromium.launch(channel="chrome")
            pg = b.new_page()
            pg.goto(html_path.as_uri())
            pg.emulate_media(media="print")
            with tempfile.NamedTemporaryFile(suffix=".pdf") as f:
                pg.pdf(path=f.name, format="A4", print_background=True)
                data = Path(f.name).read_bytes()
            b.close()
        return len(re.findall(rb"/Type\s*/Page[^s]", data))
    except Exception:
        return None


if __name__ == "__main__":
    sys.exit(main())
