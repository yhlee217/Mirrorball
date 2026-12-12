"""hayewoni.com 을 AI 비서가 읽기 좋게(12.12 운영자 '뮤즈와 연동' → 1번 추천).

손님이 뮤즈(Meta) · ChatGPT · 네이버 AI 같은 비서에게 '하예원 디자이너 예약 · 위치 · 이번 주 쉬나'를 시키면 비서가 페이지를
읽는다. 비서 · 검색은 화면 스크립트를 돌리지 않을 수 있어, 배포 때 지금 공지 · 휴가(site_public)를 읽어 카드를 본문에 미리
그리고(열리면 스크립트가 최신으로 갈아끼운다), 구조화 데이터에 주소 · 예약(ReserveAction) · 쉬는 날을, llms.txt 에 글 요약을 싣는다.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

NOW = {"today": "2026-12-12",
       "notices": [{"title": "연말 휴무 안내", "body": "예약은 네이버로 남겨 주세요.", "from": "2026-12-10", "until": "2026-12-26"}],
       "off": [{"from": "2026-12-24", "to": "2026-12-26"}]}


def _build(tmp_path, monkeypatch, now=NOW, ok=True):
    anon = "h." + base64.urlsafe_b64encode(json.dumps({"role": "anon"}).encode()).decode().rstrip("=") + ".s"
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", anon)
    (tmp_path / "designers").mkdir()
    shutil.copy(ROOT / "designers" / "hayewoni.yaml", tmp_path / "designers" / "hayewoni.yaml")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(build, "fetch_site_content", lambda api: None)
    monkeypatch.setattr(build, "fetch_site_public", lambda api: (ok, now if ok else None))
    monkeypatch.setattr(sys, "argv", ["build.py", "--root", "designers/hayewoni.yaml"])
    build.main()
    return tmp_path / "dist"


def _ld(html: str) -> list[dict]:
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def test_notice_card_is_in_the_page_itself(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch)
    ko = (dist / "index.html").read_text(encoding="utf-8")
    en = (dist / "en" / "index.html").read_text(encoding="utf-8")
    card = ko[ko.index('<div id="mb-notice">'):ko.index('<div class="cta-row')]
    assert "hidden" not in card.split(">")[0]
    for part in ("NOTICE · 공지", "연말 휴무 안내", "12.24(목) ~ 12.26(토) 휴무", "예약은 네이버로 남겨 주세요."):
        assert part in card, part
    en_card = en[en.index('<div id="mb-notice">'):en.index('<div class="cta-row')]
    assert "Closed" in en_card and "Thu, Dec 24 – Sat, Dec 26" in en_card and "연말" not in en_card   # 영어판은 휴무만
    assert json.loads((dist / "notice.json").read_text(encoding="utf-8")) == NOW                      # 자동 반영이 견줄 것
    js = ko[ko.index('id="mb-notice-cfg"'):]
    assert "while (box.firstChild) box.removeChild(box.firstChild);" in js and "box.hidden = true; return;" in js


def test_structured_data_has_address_booking_and_closed_days(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch)
    person = _ld((dist / "index.html").read_text(encoding="utf-8"))[0]
    shop = person["worksFor"]
    assert person["url"] == "https://hayewoni.com/"
    assert shop["address"]["streetAddress"].startswith("서울 영등포구")
    assert shop["potentialAction"]["@type"] == "ReserveAction"
    assert shop["potentialAction"]["target"]["urlTemplate"].startswith("https://m.booking.naver.com/")
    assert shop["specialOpeningHoursSpecification"] == [
        {"@type": "OpeningHoursSpecification", "validFrom": "2026-12-24", "validThrough": "2026-12-26", "opens": "00:00", "closes": "00:00"}]


def test_llms_txt_summarizes_the_page(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch)
    txt = (dist / "llms.txt").read_text(encoding="utf-8")
    assert txt.startswith("# 하예원 (Hayewoni) — 부원장 · 살롱톤")
    for part in ("- 웹사이트: https://hayewoni.com/ (English: https://hayewoni.com/en/)", "- 예약: 네이버 예약 https://m.booking.naver.com/",
                 "- 인스타그램: https://instagram.com/hayewoni (문의는 DM)", "- 주소: 서울 영등포구", "## 지금 알림 (2026-12-12 기준)",
                 "- 휴무: 12.24(목) ~ 12.26(토)", "- 공지: 연말 휴무 안내 — 예약은 네이버로 남겨 주세요.", "## 전문 시술", "## 자주 묻는 질문"):
        assert part in txt, part
    assert not (dist / "hayewoni" / "llms.txt").exists()                                              # 맨 앞으로 옮겨졌다


def test_unreadable_notices_keep_the_page_and_skip_notice_json(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch, ok=False)
    ko = (dist / "index.html").read_text(encoding="utf-8")
    assert '<div id="mb-notice" hidden>' in ko and not (dist / "notice.json").exists()
    assert "## 지금 알림" not in (dist / "llms.txt").read_text(encoding="utf-8")
    assert "specialOpeningHoursSpecification" not in ko


def test_nothing_showing_today_means_a_hidden_slot(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch, now={"today": "2026-12-12", "notices": [], "off": []})
    ko = (dist / "index.html").read_text(encoding="utf-8")
    assert '<div id="mb-notice" hidden>' in ko and "- 없음" in (dist / "llms.txt").read_text(encoding="utf-8")


# ── 인스타 DM AI 답변용 정보(12.12 '뮤즈와 연동' 2번) ─────────────────────────
def test_dm_info_card_copies_the_page_summary():
    from tsnode import run_ts

    web = ROOT / "web"
    mgr = (web / "app" / "site" / "site-manager.tsx").read_text(encoding="utf-8")
    assert "인스타 DM AI 답변용 정보" in mgr and "copy(dmPlain(p.dmText!)" in mgr and "copy(p.siteUrl" in mgr
    page = (web / "app" / "site" / "page.tsx").read_text(encoding="utf-8")
    assert "page.site_url + 'llms.txt'" in page and "cache:" not in page                       # Cloudflare 가 모르는 옵션 금지
    got = run_ts(["lib/site.ts"], "const { dmPlain } = require('./site.js'); out(dmPlain(D.md));",
                 {"md": "# 하예원 — 부원장\n\n> 정교한 커트\n\n\n\n## 지금 알림\n- 휴무: 12.24(목)\n"})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert got == "하예원 — 부원장\n\n정교한 커트\n\n지금 알림\n- 휴무: 12.24(목)"
