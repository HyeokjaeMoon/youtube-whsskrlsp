#!/usr/bin/env python3
"""summary.json + assets/template.html -> 요약 HTML 한 파일.

사용법:
  python3 build_html.py summary.json -o 요약.html

하는 일:
  1. 필수 필드와 섹션 키 검사
  2. 한국어 비율, 분량 예산(1시간 = 약 2,400자), 타임스탬프 범위 검사
  3. SVG 정화(script, on* 속성, foreignObject, 외부 링크 제거)
  4. 템플릿에 JSON을 넣어 HTML 저장
문제는 경고로 출력하고, 치명적인 문제만 실패(exit 1)로 처리한다.
"""
import argparse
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
SOURCES = {"manual", "auto", "whisper"}
MAX_VISUALS = 3
CHARS_PER_HOUR = 1300  # A4 약 3장(11pt, 시각자료 2~3개, 사실 확인 포함) 실측 기준
PAGES_PER_HOUR = 3

HANGUL = re.compile(r"[가-힣]")
LATIN = re.compile(r"[A-Za-z]")


def korean_ok(text: str) -> bool:
    """글자 중 한글이 충분히 많은지. 괄호 속 영어 원어는 빼고 센다."""
    t = re.sub(r"\([^)]*\)", "", text)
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

    body_chars = 0
    texts = list(data.get("tldr", []))
    for s in secs:
        texts.append(s.get("title", ""))
        for i, it in enumerate(s.get("items", [])):
            texts.append(it.get("text", ""))
            body_chars += len(it.get("text", ""))
            where = f"{s.get('key')}[{i}]"
            check_ts(it.get("ts"), where)
            if not it.get("ts"):
                warns.append(f"{where}: 타임스탬프 없음")
            if it.get("fc") and it["fc"] not in fc_ids:
                warns.append(f"{where}: fact_checks에 없는 id {it['fc']}")
            if it.get("visual") and it["visual"] not in vis_ids:
                warns.append(f"{where}: visuals에 없는 id {it['visual']}")
    body_chars += sum(len(t) for t in data.get("tldr", []))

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
    if len(visuals) > MAX_VISUALS:
        warns.append(f"시각자료 {len(visuals)}개 (권장 최대 {MAX_VISUALS}개)")
    for v in visuals:
        texts.append(v.get("caption", ""))
        check_ts(v.get("ts"), f"visual {v.get('id')}")
        try:
            if v.get("spec") and not v.get("svg"):
                v["svg"] = render_svg(v["spec"], uid=str(v.get("id", "v")))
            v.pop("spec", None)
            v["svg"] = sanitize_svg(v.get("svg", ""))
        except (ValueError, KeyError, TypeError) as e:
            errors.append(f"visual {v.get('id')}: {e}")

    minutes = dur / 60 if dur else 60
    budget = int(min(2000, max(600, CHARS_PER_HOUR * minutes / 60)))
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
