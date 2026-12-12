"""data(dict) -> schema.org JSON-LD dict (Person / FAQPage).

입력값에서 자동 생성. knowsAbout/specialties 등 겹치는 값은 입력 쪽에서
한 번만 받도록 하고(중복 입력 최소화), 여기서는 받은 dict 만 매핑한다.
"""

from __future__ import annotations


def _korean_name_plain(data: dict) -> str:
    return (data.get("korean_name") or "").replace(" ", "")


def _instagram_url(data: dict) -> str:
    return f"https://instagram.com/{data.get('instagram', '')}"


def _http(v: object) -> str:
    v = (v or "").strip() if isinstance(v, str) else ""
    return v if v.startswith(("https://", "http://")) else ""


def person_ld(data: dict) -> dict:
    ld = {
        "@context": "https://schema.org",
        "@type": "Person",
        "name": _korean_name_plain(data),
        "alternateName": data.get("instagram", ""),
        "jobTitle": data.get("role", ""),
        "worksFor": {
            "@type": data.get("business_type", "HairSalon"),
            "name": data.get("salon", ""),
            "address": {
                "@type": "PostalAddress",
                "addressLocality": data.get("address_locality", ""),
                "addressRegion": data.get("address_region", ""),
                "addressCountry": "KR",
            },
        },
        "knowsAbout": list(data.get("knows_about", [])),
        "sameAs": [_instagram_url(data)],
    }
    # AI 비서 · 검색이 손님 대신 찾고 움직일 때 쓰는 칸(12.12 — 뮤즈 등). 값이 있을 때만 — 없으면 예전과 같다.
    if _http(data.get("site_url")):
        ld["url"] = data["site_url"].strip()
    if _http(data.get("photo_url")):
        ld["image"] = data["photo_url"].strip()
    street = ((data.get("location") or {}).get("address") or "").strip()
    if street and "[" not in street:
        ld["worksFor"]["address"]["streetAddress"] = street
    if _http(data.get("booking_url")):
        ld["worksFor"]["potentialAction"] = {
            "@type": "ReserveAction",
            "target": {"@type": "EntryPoint", "urlTemplate": data["booking_url"].strip()},
        }
    off = (data.get("notice_now") or {}).get("off") if isinstance(data.get("notice_now"), dict) else None
    if off:   # 앞으로 쉬는 날(배포 때 기준) — schema.org 관례: 여는 · 닫는 시각이 모두 00:00 이면 그날은 닫음
        ld["worksFor"]["specialOpeningHoursSpecification"] = [
            {"@type": "OpeningHoursSpecification", "validFrom": r["from"], "validThrough": r["to"],
             "opens": "00:00", "closes": "00:00"}
            for r in off if isinstance(r, dict) and r.get("from") and r.get("to")
        ]
    return ld


def faq_ld(data: dict) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": f.get("q", ""),
                "acceptedAnswer": {"@type": "Answer", "text": f.get("a", "")},
            }
            for f in data.get("faq", [])
        ],
    }
