#!/usr/bin/env python3
"""미용사 프로필 정적 사이트 생성기 — CLI 빌드 엔트리.

사용법:
    python build.py designers/hayewoni.yaml          # 한 명
    python build.py --all                             # designers/*.yaml 전부
    python build.py --root designers/hayewoni.yaml   # 한 명을 사이트 맨 앞으로(커스텀 도메인 — 배포가 쓰는 것)

YAML 로드 → 검증 → core.render → dist/{slug}/index.html(--root 면 dist/index.html, 옛 dist/{slug}/ 엔 이동 페이지).
배포: push 하면 GitHub Actions(deploy-github-pages)가 --root 로 빌드해 https://hayewoni.com/ 에 발행한다.
"""

from __future__ import annotations

import base64
import glob
import json
import os
import re
import sys
from pathlib import Path

import yaml

import core
import validate

_JSONLD_RE = re.compile(
    r'<script type="application/ld\+json">(.*?)</script>', re.DOTALL
)


def load_yaml(path: str) -> dict:
    return yaml.safe_load(Path(path).read_text(encoding="utf-8"))


def check_jsonld(html: str) -> int:
    """렌더된 HTML 의 JSON-LD 블록이 유효한 JSON 인지 파싱 검증. 개수 반환."""
    blocks = _JSONLD_RE.findall(html)
    if not blocks:
        raise ValueError("JSON-LD 스크립트가 없습니다")
    for i, block in enumerate(blocks):
        try:
            json.loads(block)
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON-LD[{i}] 파싱 실패: {e}") from e
    return len(blocks)


def _is_public_key(key: str) -> bool:
    """공개 키(anon · publishable)인가 — 서비스 키가 손님 페이지에 박히는 일이 없게. JWT 면 role 이 anon 이어야 한다."""
    if key.startswith("sb_publishable_"):
        return True
    parts = key.split(".")
    if len(parts) != 3:
        return False
    try:
        pad = parts[1] + "=" * (-len(parts[1]) % 4)
        return json.loads(base64.urlsafe_b64decode(pad)).get("role") == "anon"
    except (ValueError, json.JSONDecodeError):
        return False


def site_api(data: dict) -> dict | None:
    """빌드 환경의 Supabase 주소 · 공개 키(개선 계획 v18) — 없거나 서비스 키면 None."""
    url = os.environ.get("SUPABASE_URL", "").strip().rstrip("/")
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not re.fullmatch(r"https://[a-z0-9.-]+", url) or not _is_public_key(key):
        return None
    return {"url": url, "key": key, "slug": data["slug"]}


def notice_api(data: dict) -> dict | None:
    """공지 · 휴무(개선 계획 v18) — yaml 에 notices: true 이고 빌드 환경에 Supabase 주소 · 공개 키가 있을 때만.

    손님 페이지가 열릴 때 공개 함수(0030 site_public — 오늘 보일 공지 · 휴가 날짜만)를 부른다. 공개 키는 원래 공개용이다
    (앱 화면 코드에도 들어 있다). 서비스 키면 넣지 않는다.
    """
    return site_api(data) if data.get("notices") else None


# ── 앱에서 고친 내용(개선 계획 v18 P1) ─────────────────────────────────────────
# 앱(/site/content, web/lib/site-content.ts)이 고치는 칸만 YAML 위에 덮는다. 사진 · 이름 · 도메인 · 디자인은 YAML 그대로.
EDIT_KEYS = ("tagline", "specialties", "about", "faq", "booking_url", "instagram")
EN_EDIT_KEYS = ("tagline", "specialties", "about", "faq")
# 사진(프로필 · 작업) — 0031 site-photos 버킷의 경로. 앱 서버가 붙이는 모양 그대로만(web/lib/site-content.ts PHOTO_PATH).
PHOTO_PATH = re.compile(r"[a-z0-9_-]{1,40}/[0-9a-f-]{36}\.(jpg|webp|png)")
PHOTOS_MAX = 9


class ContentError(RuntimeError):
    """고친 내용을 못 읽었거나 모양이 틀렸다 — 배포를 멈춘다(지난 페이지가 그대로 남는다)."""


def fetch_site_content(api: dict) -> dict | None:
    """앱에서 고친 내용(0030 site_content, 공개 키). 고친 적 없으면 None — 저장소 YAML 그대로.

    함수가 없으면(404 — 0030 전) None. 그 밖의 실패(DB 가 멈춤 · 네트워크)는 ContentError — 고친 내용이 예전 YAML 로
    되돌아간 페이지가 배포되지 않게 빌드를 멈춘다.
    """
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        api["url"] + "/rest/v1/rpc/site_content",
        data=json.dumps({"p_slug": api["slug"]}).encode("utf-8"),
        headers={"apikey": api["key"], "Authorization": "Bearer " + api["key"], "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (빌드 환경의 Supabase 주소)
            body = json.loads(r.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise ContentError(f"고친 내용을 못 읽었다(HTTP {exc.code}) — 배포를 멈춘다") from exc
    except Exception as exc:  # noqa: BLE001
        raise ContentError(f"고친 내용을 못 읽었다({type(exc).__name__}) — 배포를 멈춘다") from exc
    content = body.get("content") if isinstance(body, dict) else None
    if not isinstance(content, dict):
        return None
    # 고친 시각 — content.json 에 함께 실어, 자동 반영(site-content-check)이 '이미 나갔나'를 견준다
    return {**content, "_updated_at": body.get("updated_at")}


def _lang_ok(c: dict, keys: tuple[str, ...]) -> bool:
    def strs(v):
        return isinstance(v, list) and all(isinstance(x, str) and len(x) <= 1000 for x in v)

    def objs(v, need):
        return isinstance(v, list) and len(v) <= 20 and all(
            isinstance(x, dict) and all(isinstance(x.get(k), str) and len(x[k]) <= 1500 for k in need) for x in v)

    checks = {
        "tagline": lambda v: isinstance(v, str) and 0 < len(v) <= 600,
        "specialties": lambda v: objs(v, ("name", "desc")) and len(v) > 0,
        "about": lambda v: strs(v) and len(v) > 0,
        "faq": lambda v: objs(v, ("q", "a")),
        "booking_url": lambda v: isinstance(v, str) and re.fullmatch(r"https://[^\s\"'<>]+", v) is not None,
        "instagram": lambda v: isinstance(v, str) and re.fullmatch(r"[A-Za-z0-9._]{1,30}", v) is not None,
    }
    if any(k in c and not checks[k](c[k]) for k in keys):
        return False
    loc = c.get("location")
    return loc is None or (isinstance(loc, dict) and all(isinstance(loc.get(k, ""), str) for k in ("address", "directions")))


def _photos_ok(content: dict) -> bool:
    photo = content.get("photo", "")
    if photo and not (isinstance(photo, str) and PHOTO_PATH.fullmatch(photo)):
        return False
    photos = content.get("photos", [])
    return isinstance(photos, list) and len(photos) <= PHOTOS_MAX and all(
        isinstance(x, dict) and isinstance(x.get("img"), str) and PHOTO_PATH.fullmatch(x["img"])
        and isinstance(x.get("caption", ""), str) and len(x.get("caption", "")) <= 80
        and isinstance(x.get("caption_en", ""), str) and len(x.get("caption_en", "")) <= 120 for x in photos)


def merge_content(data: dict, content: dict | None) -> dict:
    """고친 칸만 YAML 위에 덮는다. 모양이 틀리면 ContentError(배포를 멈춘다).

    사진은 경로만 남겨 둔다(_site_photo · _site_photos) — 받아서 손님 페이지 안에 싣는 건 build_one(place_photos).
    """
    if not content:
        return data
    if not _lang_ok(content, EDIT_KEYS) or not _photos_ok(content) or (content.get("en") is not None and not (
            isinstance(content["en"], dict) and _lang_ok(content["en"], EN_EDIT_KEYS))):
        raise ContentError("고친 내용의 모양이 틀렸다 — 배포를 멈춘다(앱 /site/content 에서 다시 저장)")
    out = dict(data)
    for k in EDIT_KEYS:
        if k in content:
            out[k] = content[k]
    if isinstance(content.get("location"), dict):
        out["location"] = {**(data.get("location") or {}), **content["location"]}
    en = content.get("en")
    if isinstance(en, dict) and isinstance(data.get("en"), dict):
        e = dict(data["en"])
        for k in EN_EDIT_KEYS:
            if k in en:
                e[k] = en[k]
        if isinstance(en.get("location"), dict):
            e["location"] = {**(e.get("location") or {}), **en["location"]}
        out["en"] = e
    if content.get("photo"):
        out["_site_photo"] = content["photo"]
    if content.get("photos"):
        out["_site_photos"] = content["photos"]
    if content.get("_updated_at"):
        out["_content_updated_at"] = content["_updated_at"]
    return out


def fetch_photo(api: dict, path: str) -> bytes:
    """올린 사진 한 장(0031 site-photos, 공개 주소). 못 받거나 사진이 아니면 ContentError — 사진이 빠진 페이지가 나가지 않게."""
    import urllib.request

    url = f"{api['url']}/storage/v1/object/public/site-photos/{path}"
    try:
        with urllib.request.urlopen(urllib.request.Request(url), timeout=20) as r:  # noqa: S310 (빌드 환경의 Supabase 주소)
            body = r.read(6 * 1024 * 1024 + 1)
    except Exception as exc:  # noqa: BLE001
        raise ContentError(f"사진을 못 받았다({path}: {type(exc).__name__}) — 배포를 멈춘다") from exc
    jpeg, png, webp = body[:3] == b"\xff\xd8\xff", body[:4] == b"\x89PNG", body[:4] == b"RIFF" and body[8:12] == b"WEBP"
    if len(body) > 6 * 1024 * 1024 or not (jpeg or png or webp):
        raise ContentError(f"사진이 아니거나 너무 크다({path}) — 배포를 멈춘다")
    return body


def fetch_site_public(api: dict) -> tuple[bool, object]:
    """지금 손님 페이지에 보일 공지 · 휴가(0030 site_public, 공개 키) — (읽었나, 값). 못 읽어도 빌드는 계속한다(페이지가 열릴 때
    다시 읽는다). 배포 때 읽어 두는 건 AI 비서 · 검색처럼 화면 스크립트를 돌리지 않고 읽는 쪽도 공지 · 휴무를 보게 하려는 것."""
    import urllib.request

    req = urllib.request.Request(
        api["url"] + "/rest/v1/rpc/site_public",
        data=json.dumps({"p_slug": api["slug"]}).encode("utf-8"),
        headers={"apikey": api["key"], "Authorization": "Bearer " + api["key"], "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (빌드 환경의 Supabase 주소)
            return True, json.loads(r.read().decode("utf-8") or "null")
    except Exception:  # noqa: BLE001
        return False, None


def llms_txt(data: dict) -> str:
    """AI 비서 · 검색이 읽기 쉬운 요약(llms.txt) — 사람이 보는 페이지와 같은 내용을 글로만. 손님 정보는 없다."""
    loc = data.get("location") or {}
    site = (data.get("site_url") or "").strip()
    name = (data.get("korean_name") or "").replace(" ", "")
    lines = [f"# {name} ({data.get('display_name', '')}) — {data.get('role', '')} · {data.get('salon', '')}", ""]
    tag = " ".join((data.get("tagline") or "").split())
    if tag:
        lines += [f"> {tag}", ""]
    if site:
        lines.append(f"- 웹사이트: {site}" + (f" (English: {site.rstrip('/')}/en/)" if data.get("en") else ""))
    if data.get("booking_url"):
        lines.append(f"- 예약: 네이버 예약 {data['booking_url']}")
    if data.get("instagram"):
        lines.append(f"- 인스타그램: https://instagram.com/{data['instagram']} (문의는 DM)")
    if loc.get("address"):
        lines.append(f"- 주소: {loc['address']}")
    if loc.get("directions"):
        lines.append(f"- 찾아오시는 길: {loc['directions']}")
    now = data.get("notice_now") if isinstance(data.get("notice_now"), dict) else None
    if now is not None:
        items = [f"- 휴무: {core.range_label(r, 'ko')}" for r in now.get("off") or []]
        items += [f"- 공지: {n.get('title', '')}" + (f" — {' '.join(n.get('body', '').split())}" if n.get("body") else "")
                  for n in now.get("notices") or []]
        lines += ["", f"## 지금 알림 ({now.get('today', '')} 기준)", *(items or ["- 없음"])]
    lines += ["", "## 전문 시술"]
    lines += [f"- {s.get('name', '')}" + (" (시그니처)" if s.get("signature") else "") + (f": {s['desc']}" if s.get("desc") else "")
              for s in data.get("specialties") or []]
    if data.get("about"):
        lines += ["", "## 소개", *[f"- {a}" for a in data["about"]]]
    if data.get("faq"):
        lines += ["", "## 자주 묻는 질문"]
        for f in data["faq"]:
            lines += [f"### {f.get('q', '')}", f.get("a", ""), ""]
    return "\n".join(lines).rstrip() + "\n"


def place_photos(data: dict, api: dict | None, out_dir: Path) -> dict:
    """올린 사진을 받아 손님 페이지 안(img/)에 싣고, 템플릿이 쓰는 칸(photo_url · photos · en.photos)을 채운다."""
    photo, photos = data.get("_site_photo"), data.get("_site_photos") or []
    out = {k: v for k, v in data.items() if k not in ("_site_photo", "_site_photos")}
    if not (photo or photos):
        return out
    if not api:
        raise ContentError("사진을 받을 빌드 환경(SUPABASE_URL)이 없다 — 배포를 멈춘다")
    img = out_dir / "img"
    img.mkdir(parents=True, exist_ok=True)
    base = (out.get("site_url") or "").strip()
    base = base if base.endswith("/") else (base + "/" if base else "")

    def put(path: str) -> str:
        name = path.split("/", 1)[1]
        (img / name).write_bytes(fetch_photo(api, path))
        return f"{base}img/{name}"   # 사이트 주소가 있으면 절대 주소(og:image · 영어판에서도 맞다)

    if photo:
        out["photo_url"] = put(photo)
    if photos:
        srcs = [put(p["img"]) for p in photos]
        out["photos"] = [{"src": s, "caption": p.get("caption", "")} for s, p in zip(srcs, photos)]
        if isinstance(out.get("en"), dict):
            out["en"] = {**out["en"], "photos": [
                {"src": s, "caption": p.get("caption_en") or p.get("caption", "")} for s, p in zip(srcs, photos)]}
    return out


def content_snapshot(data: dict) -> dict:
    """지금 페이지에 나간 고칠 수 있는 칸(content.json) — 앱이 처음 고칠 때 여기서 시작하고, 사라진 내용을 되살릴 때도 쓴다."""
    def lang(d: dict) -> dict:
        loc = d.get("location") or {}
        return {
            "tagline": (d.get("tagline") or "").strip(),
            "specialties": [{k: v for k, v in s.items() if k in ("name", "desc", "signature")} for s in d.get("specialties") or []],
            "about": list(d.get("about") or []),
            "faq": [{"q": f.get("q", ""), "a": f.get("a", "")} for f in d.get("faq") or []],
            "location": {"address": loc.get("address", ""), "directions": loc.get("directions", "")},
        }

    snap = {**lang(data), "booking_url": data.get("booking_url", ""), "instagram": data.get("instagram", "")}
    # 이 페이지에 실린 '앱에서 고친 내용'의 시각(없으면 저장소 YAML 그대로) — 자동 반영이 DB 와 견준다
    snap["updated_at"] = data.get("_content_updated_at")
    if isinstance(data.get("en"), dict):
        snap["en"] = lang(data["en"])
    # 고칠 수 없는 칸 — 앱의 '내용 고치기'가 손님 화면과 같은 모양으로 그릴 때만 쓴다(사진은 앱 보안 정책상 그리지 않는다)
    en = data.get("en") if isinstance(data.get("en"), dict) else {}
    snap["view"] = {
        "display_name": data.get("display_name", ""), "korean_name": data.get("korean_name", ""),
        "role": data.get("role", ""), "salon": data.get("salon", ""),
        "portfolio_labels": list(data.get("portfolio_labels") or []),
        "en": {"role": en.get("role", ""), "salon": en.get("salon", ""),
               "portfolio_labels": list(en.get("portfolio_labels") or [])},
    }
    return snap


def build_one(path: str, dist: str = "dist") -> dict:
    """한 명 빌드. {slug, out_path, warnings} 반환. 실패 시 예외."""
    data = load_yaml(path)
    if not data or not data.get("slug"):
        raise ValueError(f"{path}: slug 가 없습니다")

    warnings = validate.validate(data)  # 필수 누락이면 ValueError
    notes: list[str] = []   # 빌드 환경 안내(데이터 경고가 아니다) — 로컬 빌드엔 Supabase 가 없다
    if data.get("editable"):
        site = site_api(data)
        if site:
            data = place_photos(merge_content(data, fetch_site_content(site)), site, Path(dist) / data["slug"])
            warnings = validate.validate(data)
        else:
            notes.append("앱에서 고친 내용 건너뜀 — 빌드 환경에 SUPABASE_URL · SUPABASE_ANON_KEY(공개 키)가 없다(YAML 그대로)")
    api = notice_api(data)
    notice_raw: tuple[bool, object] | None = None
    if api:
        data = {**data, "notice_api": api}
        notice_raw = fetch_site_public(api)
        if notice_raw[0]:
            data["notice_now"] = notice_raw[1] if isinstance(notice_raw[1], dict) else {}
        else:
            notes.append("지금 공지 · 휴무를 못 읽었다 — 손님 페이지가 열릴 때 다시 읽는다")
    elif data.get("notices"):
        notes.append("공지 · 휴무 건너뜀 — 빌드 환경에 SUPABASE_URL · SUPABASE_ANON_KEY(공개 키)가 없다")
    html = core.render(data)
    check_jsonld(html)

    out = Path(dist) / data["slug"] / "index.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    if data.get("editable"):   # 앱이 처음 고칠 때 시작점 · 되살리기용(개선 계획 v18 P1)
        (out.parent / "content.json").write_text(
            json.dumps(content_snapshot(data), ensure_ascii=False, indent=1), encoding="utf-8")
    if notice_raw and notice_raw[0]:   # 배포 때 실린 공지 · 휴무 — 자동 반영(site-content-check)이 DB 와 견준다
        (out.parent / "notice.json").write_text(json.dumps(notice_raw[1], ensure_ascii=False), encoding="utf-8")
    if (data.get("site_url") or "").strip():   # AI 비서 · 검색용 요약
        (out.parent / "llms.txt").write_text(llms_txt(data), encoding="utf-8")

    # 상대경로 photo_url(예: assets/x.jpg)이면 designers/ 의 원본을 dist 로 복사.
    warnings = list(warnings)
    photo = (data.get("photo_url") or "").strip()
    if photo and not photo.startswith(("http://", "https://", "data:")):
        src = Path("designers") / photo
        if src.exists():
            dst = out.parent / photo
            dst.parent.mkdir(parents=True, exist_ok=True)
            import shutil
            shutil.copy(src, dst)
        else:
            warnings.append(f"photo_url 파일 없음: {src} (사진을 넣어주세요)")

    # 영어 버전: 'en' 블록이 있으면 dist/{slug}/en/index.html 추가 생성.
    site_url = (data.get("site_url") or "").strip()
    en_url = ""
    if data.get("en"):
        html_en = core.render(data, lang="en")
        check_jsonld(html_en)
        out_en = out.parent / "en" / "index.html"
        out_en.parent.mkdir(parents=True, exist_ok=True)
        out_en.write_text(html_en, encoding="utf-8")
        if site_url:
            en_url = site_url.rstrip("/") + "/en/"

    # 예약·프로필 QR (segno 설치 시). 인쇄·인스타·거울용.
    try:
        import qr as _qr
        _qr.for_designer(path, dist)
    except Exception as exc:
        warnings.append(f"QR 생성 건너뜀: {type(exc).__name__}: {exc}")

    return {
        "slug": data["slug"],
        "out_path": out,
        "warnings": warnings,
        "notes": notes,
        "site_url": site_url,
        "en_url": en_url,
    }


def _redirect_page(to: str, canonical: str) -> str:
    """옛 주소에 남기는 이동 페이지. to 는 상대 경로라 도메인을 GitHub 에 넣기 전(github.io/Mirrorball/)에도 맞다."""
    from html import escape

    canon = f'<link rel="canonical" href="{escape(canonical)}">\n' if canonical else ""
    return (
        '<!DOCTYPE html>\n<html lang="ko">\n<head>\n<meta charset="UTF-8">\n'
        '<meta name="robots" content="noindex">\n'
        f"{canon}"
        f'<meta http-equiv="refresh" content="0; url={to}">\n'
        f"<script>location.replace({json.dumps(to)} + location.search + location.hash);</script>\n"
        "<title>새 주소로 옮겼어요</title>\n</head>\n"
        f'<body><p><a href="{to}">새 주소로 이동</a></p></body>\n</html>\n'
    )


def publish_root(built: dict, dist: str = "dist") -> Path:
    """한 명을 사이트 맨 앞으로 — 커스텀 도메인(2026-12-05 hayewoni.com). 새 첫 화면 경로를 돌려준다.

    dist/{slug}/ 의 결과물(한국어 · en/ · QR)을 dist/ 로 옮기고, dist/{slug}/ · dist/{slug}/en/ 엔 이동 페이지만 남긴다.
    옛 주소(…github.io/Mirrorball/{slug}/)로 오면 GitHub 이 새 도메인의 /{slug}/ 로 보내고, 이동 페이지가 맨 앞으로
    보낸다. 이동은 상대 경로('../')라 도메인을 GitHub 에 넣기 전(github.io/Mirrorball/{slug}/ → /Mirrorball/)에도 맞다.
    """
    import shutil

    root = Path(dist)
    src = root / built["slug"]
    for p in list(src.iterdir()):
        dst = root / p.name
        if dst.is_dir():
            shutil.rmtree(dst)
        elif dst.exists():
            dst.unlink()
        shutil.move(str(p), str(dst))
    (src / "index.html").write_text(_redirect_page("../", built.get("site_url", "")), encoding="utf-8")
    if (root / "en" / "index.html").exists():
        (src / "en").mkdir(exist_ok=True)
        (src / "en" / "index.html").write_text(
            _redirect_page("../../en/", built.get("en_url", "")), encoding="utf-8")
    return root / "index.html"


def write_site_files(built: list[dict], dist: str = "dist") -> list[Path]:
    """robots.txt 항상 + site_url 있는 프로필로 sitemap.xml 생성."""
    from urllib.parse import urlparse

    dist_p = Path(dist)
    dist_p.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    urls = [b["site_url"] for b in built if b.get("site_url")]
    urls += [b["en_url"] for b in built if b.get("en_url")]
    if urls:
        body = "\n".join(f"  <url><loc>{u}</loc></url>" for u in urls)
        sitemap = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{body}\n</urlset>\n"
        )
        p = dist_p / "sitemap.xml"
        p.write_text(sitemap, encoding="utf-8")
        written.append(p)

    robots = "User-agent: *\nAllow: /\n"
    if urls:
        o = urlparse(urls[0])
        robots += f"Sitemap: {o.scheme}://{o.netloc}/sitemap.xml\n"
    p = dist_p / "robots.txt"
    p.write_text(robots, encoding="utf-8")
    written.append(p)
    return written


def main() -> None:
    args = sys.argv[1:]
    if not args:
        raise SystemExit("사용법: python build.py designers/{slug}.yaml | --all | --root designers/{slug}.yaml")

    root = args[0] == "--root"
    if root:
        args = args[1:]
        if len(args) != 1 or args[0].startswith("--"):
            raise SystemExit("--root 는 한 명만: python build.py --root designers/{slug}.yaml")

    if args[0] == "--all":
        paths = sorted(glob.glob("designers/*.yaml"))
        if not paths:
            raise SystemExit("designers/*.yaml 이 없습니다")
    else:
        paths = [args[0]]

    built: list[dict] = []
    failed: list[tuple[str, str]] = []
    for p in paths:
        try:
            r = build_one(p)
            built.append(r)
            print(f"✓ {r['slug']:<14} → {r['out_path']}")
            for w in r["warnings"]:
                print(f"    ⚠ {w}")
            for n in r.get("notes", []):
                print(f"    ℹ {n}")
        except Exception as exc:
            failed.append((p, str(exc)))
            print(f"✗ {p}\n    {exc}")

    if root and built:
        r = built[0]
        r["out_path"] = publish_root(r)
        print(f"✓ 맨 앞으로 → {r['out_path']} (옛 dist/{r['slug']}/ 엔 이동 페이지)")

    site_files = write_site_files(built) if built else []
    for p in site_files:
        print(f"✓ {p}")

    print("\n" + "=" * 52)
    print(f"빌드 성공: {len(built)}  /  실패: {len(failed)}")
    for r in built:
        n = len(r["warnings"])
        print(f"  - {r['slug']}: {r['out_path']}" + (f"  (경고 {n})" if n else ""))
    if failed:
        print("실패 목록:")
        for p, e in failed:
            print(f"  - {p}: {e.splitlines()[0]}")
    print("=" * 52)
    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
