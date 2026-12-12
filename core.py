"""빌드 코어 — render(data: dict) -> str.

입력 방식과 무관한 재사용 코어. 지금은 YAML(build.py)이 dict 를 넘기지만,
나중에 웹 폼이 같은 dict 를 넘기면 그대로 재사용된다.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import schema

TEMPLATE_DIR = Path(__file__).parent / "templates"
TEMPLATE_NAME = "profile.html.j2"

# UI 고정 문자열(언어별). 콘텐츠(소개·FAQ 등)는 YAML 에서, UI 라벨은 여기서.
UI = {
    "ko": {
        "book": "예약하기",
        "dm_hint": "문의는 인스타그램 DM으로 편하게 주세요",
        "h2_specialties": "전문 시술",
        "h2_quiz": "어울리는 스타일 찾기",
        "h2_menu": "시술 안내",
        "h2_about": "소개",
        "h2_portfolio": "작업",
        "h2_reviews": "고객 후기",
        "h2_faq": "자주 묻는 질문",
        "h2_location": "오시는 길",
        "lab_salon": "매장",
        "lab_address": "주소",
        "lab_booking": "예약",
        "lab_directions": "찾아오시는 길",
        "booking_link": "네이버 예약",
        "booking_channels": " · 카카오톡 채널 · 인스타 DM",
        "review_count_prefix": "후기 ",
        "review_count_suffix": "건",
        "gallery_note": "※ 발행 시 인스타 대표 작업 사진으로 교체 (시술명 캡션 포함)",
        "ba_aria": "시술 전후 비교",
        "switch_label": "EN",
        "photo_open": "사진 크게 보기", "lb_close": "닫기", "lb_prev": "이전 사진", "lb_next": "다음 사진",
    },
    "en": {
        "book": "Book Now",
        "dm_hint": "Feel free to reach out via Instagram DM",
        "h2_specialties": "Specialties",
        "h2_quiz": "Find Your Style",
        "h2_menu": "Menu",
        "h2_about": "About",
        "h2_portfolio": "Work",
        "h2_reviews": "Reviews",
        "h2_faq": "FAQ",
        "h2_location": "Location",
        "lab_salon": "Salon",
        "lab_address": "Address",
        "lab_booking": "Booking",
        "lab_directions": "Getting here",
        "booking_link": "Naver booking",
        "booking_channels": " · KakaoTalk channel · Instagram DM",
        "review_count_prefix": "",
        "review_count_suffix": " reviews",
        "gallery_note": "※ Replace with signature work photos at publish (with captions)",
        "ba_aria": "Before / after comparison",
        "switch_label": "한국어",
        "photo_open": "View photo", "lb_close": "Close", "lb_prev": "Previous photo", "lb_next": "Next photo",
    },
}

# 'en' 블록이 덮어쓰는 콘텐츠 키
_EN_OVERLAY_KEYS = (
    "role", "salon", "tagline", "specialties", "about", "faq",
    "knows_about", "portfolio_labels", "menu", "reviews", "style_quiz",
    "location", "photos",
)


def _overlay_lang(data: dict, lang: str) -> dict:
    """lang=='en' 이고 data['en'] 가 있으면 해당 키를 덮어쓴 사본 반환."""
    en = data.get("en")
    if lang != "en" or not en:
        return data
    merged = dict(data)
    for k in _EN_OVERLAY_KEYS:
        if k in en:
            merged[k] = en[k]
    return merged


@lru_cache(maxsize=1)
def _env():
    from jinja2 import Environment, FileSystemLoader

    return Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=True,             # 사용자 텍스트는 자동 이스케이프
        trim_blocks=True,
        lstrip_blocks=True,
    )


def _josa_gwa(word: str) -> str:
    """마지막 글자 받침 유무로 '과'/'와' 선택."""
    if not word:
        return "와"
    last = word[-1]
    if "가" <= last <= "힣":
        return "과" if (ord(last) - 0xAC00) % 28 else "와"
    return "와"


def korean_name_plain(data: dict) -> str:
    return (data.get("korean_name") or "").replace(" ", "")


def make_title(data: dict, lang: str = "ko") -> str:
    if lang == "en":
        return (
            f"{data.get('display_name','')} | "
            f"{data.get('role','')} · {data.get('salon','')}"
        )
    return (
        f"{korean_name_plain(data)} · {data.get('display_name','')} | "
        f"{data.get('role','')} · {data.get('salon','')}"
    )


def make_description(data: dict, lang: str = "ko") -> str:
    """knows_about 를 잇고 매장·역할·이름·인스타로 마무리. 언어별 연결어."""
    items = list(data.get("knows_about", []))
    if lang == "en":
        if not items:
            spec_part = ""
        elif len(items) == 1:
            spec_part = items[0]
        else:
            spec_part = ", ".join(items[:-1]) + ", and " + items[-1]
        return (
            f"{spec_part}. {data.get('role','')} at {data.get('salon','')} "
            f"({data.get('display_name','')} / @{data.get('instagram','')})."
        )
    if not items:
        spec_part = ""
    elif len(items) == 1:
        spec_part = items[0]
    else:
        head = items[:-1]
        spec_part = "·".join(head) + _josa_gwa(head[-1]) + " " + items[-1]
    return (
        f"{spec_part}. {data.get('salon','')} {data.get('role','')} "
        f"{korean_name_plain(data)}({data.get('instagram','')})."
    )


_WD_KO = "월화수목금토일"
_WD_EN = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
_MON_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def day_label(day: str, lang: str = "ko") -> str:
    """'12.24(목)' / 'Thu, Dec 24' — 손님 페이지 공지 카드(화면 스크립트)와 같은 모양."""
    import datetime as _dt

    d = _dt.date.fromisoformat(day)
    if lang == "en":
        return f"{_WD_EN[d.weekday()]}, {_MON_EN[d.month - 1]} {d.day}"
    return f"{d.month}.{d.day}({_WD_KO[d.weekday()]})"


def range_label(r: dict, lang: str = "ko") -> str:
    a, b = r.get("from", ""), r.get("to", "")
    if a == b:
        return day_label(a, lang)
    return f"{day_label(a, lang)}{' – ' if lang == 'en' else ' ~ '}{day_label(b, lang)}"


def notice_card(now: dict | None, lang: str = "ko") -> dict | None:
    """배포 때 읽어 둔 공지 · 휴가(0030 site_public)로 소개 아래 카드를 미리 그린다 — 화면 스크립트를 돌리지 않는 AI 비서 · 검색도
    보게. 페이지가 열리면 스크립트가 최신으로 갈아끼운다(templates/profile.html.j2 render 와 같은 규칙: 영어판은 휴무만)."""
    if not isinstance(now, dict):
        return None
    en = lang == "en"
    notices = [] if en else [n for n in (now.get("notices") or []) if isinstance(n, dict)][:3]
    off = [r for r in (now.get("off") or []) if isinstance(r, dict)][:3]
    if not notices and not off:
        return None
    return {
        "kicker": "NOTICE" if en else "NOTICE · 공지",
        "title": notices[0].get("title", "") if notices else ("Closed" if en else "휴무 안내"),
        "lines": [range_label(r, lang) + ("" if en else " 휴무") for r in off],
        "body": notices[0].get("body", "") if notices else "",
        "more": [{"title": n.get("title", ""), "body": n.get("body", "")} for n in notices[1:]],
    }


def _dumps(obj: dict) -> str:
    # </script> 가 JSON 문자열에 섞여도 스크립트 태그가 깨지지 않게 이스케이프
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")


def build_context(data: dict, lang: str = "ko") -> dict:
    """템플릿에 넘길 컨텍스트 (원본 필드 + 파생 값)."""
    from markupsafe import escape

    has_en = bool(data.get("en"))
    data = _overlay_lang(data, lang)

    ctx = dict(data)
    if data.get("notice_api"):   # 공지 · 휴무(개선 계획 v18) — 손님 페이지가 열릴 때 읽을 곳(build.py notice_api)
        ctx["notice_api_json"] = _dumps({**data["notice_api"], "lang": lang})
        ctx["notice_card"] = notice_card(data.get("notice_now"), lang)   # 배포 때 읽어 둔 것으로 미리 그린 카드
    if lang == "en" and (data.get("site_url") or "").strip():
        ctx["site_url"] = data["site_url"].strip().rstrip("/") + "/en/"   # 영어판 og:url 은 영어판 주소(build.py en_url 과 같다)
    booking = (data.get("booking_url") or "").strip()
    tagline = (data.get("tagline") or "").strip()
    loc = data.get("location") or {}

    # 포트폴리오: 원본처럼 3개씩 한 행으로 (그리드 3열). 직접 이스케이프.
    labels = data.get("portfolio_labels", []) or []
    rows = [
        "".join(f"<div>{escape(l)}</div>" for l in labels[i:i + 3])
        for i in range(0, len(labels), 3)
    ]
    gallery_html = "\n      ".join(rows)

    # 후기: 평균·개수는 입력에서 파생 (중복 입력 줄이기)
    reviews = data.get("reviews") or []
    if reviews:
        stars = [int(r.get("stars") or 0) for r in reviews]
        ctx["review_avg"] = round(sum(stars) / len(stars), 1)
        ctx["review_count"] = len(reviews)

    booking_href = booking or "[예약 링크]"

    # 스타일 찾기 퀴즈: 데이터를 JSON 으로 임베드 (결과 CTA 에 예약 링크 포함)
    if data.get("style_quiz"):
        quiz_data = dict(data["style_quiz"])
        quiz_data["booking"] = booking_href
        ctx["style_quiz_json"] = _dumps(quiz_data)

    ctx.update(
        address=loc.get("address", ""),
        directions=loc.get("directions", ""),
        gallery_html=gallery_html,
        korean_name_plain=korean_name_plain(data),
        instagram_url=f"https://instagram.com/{data.get('instagram','')}",
        has_photo=bool((data.get("photo_url") or "").strip()),
        initial=(data.get("display_name") or "·")[:1].upper(),
        tagline_html="<br>".join(tagline.splitlines()),
        booking_href=booking_href,
        booking_href_loc=booking or "[네이버 예약 링크]",
        title=make_title(data, lang),
        description=make_description(data, lang),
        person_ld_json=_dumps(schema.person_ld(data)),
        faq_ld_json=_dumps(schema.faq_ld(data)),
        lang=lang,
        t=UI.get(lang, UI["ko"]),
        has_en=has_en,
        lang_switch_href=("../" if lang == "en" else "en/"),
    )
    return ctx


def render(data: dict, lang: str = "ko") -> str:
    """data dict 를 받아 완성된 정적 HTML 문자열을 반환."""
    return _env().get_template(TEMPLATE_NAME).render(**build_context(data, lang))
