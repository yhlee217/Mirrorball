"""손님 페이지 관리(개선 계획 v18 P0, 2026-12-05) — 공지 · 휴무 안내를 앱에서 쓰고 hayewoni.com 에 바로 보이게.

관리 화면은 C안(미리보기 중심), 손님 페이지는 B안(소개 아래 카드) — 12.5 운영자 선택. 관리 화면은 디자이너 앱 안(로그인 +
DB 권한)에 두고, 손님 페이지(정적)는 공개 함수 하나(site_public — 오늘 보일 공지 · 휴가 날짜만)로 읽는다.
"""

from __future__ import annotations

import base64
import json
import re
import sys
from pathlib import Path

import pytest

from tsnode import run_ts

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SQL = (ROOT / "supabase" / "migrations" / "0030_site_pages.sql").read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT))

import build  # noqa: E402
import core  # noqa: E402


# ── DB(0030) ───────────────────────────────────────────────────────────────
def test_tables_are_locked_to_store_members_and_the_operator():
    assert "if to_regprocedure('public.ops_is_reader()') is null" in SQL                       # 0027 먼저
    for t in ("site_pages", "site_notices"):
        assert f"alter table public.{t} enable row level security" in SQL
    door = "tenant_id in (select current_tenant_ids()) or public.ops_is_reader()"
    assert SQL.count(door) == 5                                                                 # 읽기 · 쓰기(using · check) · 공지
    assert "revoke all on public.site_pages, public.site_notices from anon, authenticated" in SQL
    # 앱은 주소 · 고친 사람 · 시각을 못 바꾼다 — 칸 단위로만 연다
    assert "grant update (show_offdays, content, publish_requested_at) on public.site_pages to authenticated" in SQL
    assert "grant update (title, body, show_from, show_until) on public.site_notices to authenticated" in SQL
    assert not re.search(r"grant (insert|update|all)[^;]*site_pages[^;]*to anon", SQL)


def test_db_writes_who_and_when_not_the_app():
    body = SQL[SQL.index("create or replace function public.site_touch()"):SQL.index("drop trigger if exists site_pages_touch")]
    assert "new.content_updated_by := auth.uid();" in body and "new.created_by := auth.uid();" in body
    assert "char_length(btrim(title)) between 1 and 40" in SQL and "char_length(body) <= 300" in SQL
    assert "show_until >= show_from and show_until - show_from <= 366" in SQL


def test_public_function_returns_only_todays_notices_and_vacation_dates():
    fn = SQL[SQL.index("create or replace function public.site_public"):SQL.index("create or replace function public.site_content")]
    assert "security definer" in fn and "set search_path = public" in fn
    keys = re.findall(r"jsonb_build_object\(\s*'(\w+)'", fn)
    assert keys == ["today", "title", "from"]                                                   # 바깥 · 공지 · 휴가 묶음
    assert "'notices'" in fn and "'off'" in fn
    assert "n.show_from <= s.today and n.show_until >= s.today" in fn                          # 오늘 보일 것만
    assert "(r->>'from')::date - 14 <= s.today" in fn and "case when s.show_offdays" in fn       # 14일 전부터 · 스위치
    assert "settings->'off_dates'" in fn and "s.settings)" not in fn and "'settings'" not in fn   # 다른 설정은 안 나간다
    for leak in ("pii", "dek", "customers", "phone", "email"):
        assert leak not in fn
    assert "grant execute on function public.site_public(text) to anon, authenticated" in SQL
    assert "on conflict (tenant_id) do nothing" in SQL and "'https://hayewoni.com/'" in SQL


def test_lead_days_match_between_db_and_app():
    lead = re.search(r"export const OFF_LEAD_DAYS = (\d+);", (WEB / "lib" / "site.ts").read_text(encoding="utf-8"))
    assert lead and f"(r->>'from')::date - {lead.group(1)} <= s.today" in SQL


# ── 앱 기준(lib/site) ──────────────────────────────────────────────────────
def test_status_validation_and_timeline():
    got = run_ts(["lib/site.ts"], """
const s = require('./site.js');
const T = '2026-12-12';
out({
  n: [['2026-12-05','2026-12-26'], ['2026-12-12','2026-12-12'], ['2026-12-13','2027-01-10'], ['2026-11-10','2026-12-11']]
       .map(([a, b]) => s.noticeStatus({ show_from: a, show_until: b }, T)),
  o: [['2026-12-24','2026-12-26'], ['2026-12-27','2026-12-28'], ['2026-12-01','2026-12-05'], ['2026-12-10','2026-12-13']]
       .map(([a, b]) => s.offStatus({ from: a, to: b }, T)),
  vis: s.offVisibleFrom({ from: '2027-02-06', to: '2027-02-09' }),
  bad: [{}, { title: ' ', show_from: T, show_until: T }, { title: 'x'.repeat(41), show_from: T, show_until: T },
        { title: '휴무', show_from: '2026-12-20', show_until: '2026-12-10' }, { title: '휴무', show_from: '2026-02-30', show_until: T },
        { title: '휴무', body: 'x'.repeat(301), show_from: T, show_until: T },
        { title: '휴무', show_from: '2026-01-01', show_until: '2027-01-03' }].map((x) => s.cleanNotice(x).ok),
  good: s.cleanNotice({ title: '  연말 휴무 안내 ', body: ' 쉽니다 ', show_from: T, show_until: '2026-12-26' }),
  tl: s.timeline(
    [{ id: 'a', title: '연말 휴무 안내', body: '', show_from: '2026-12-05', show_until: '2026-12-26' },
     { id: 'b', title: '1월 예약', body: '', show_from: '2026-12-27', show_until: '2027-01-10' },
     { id: 'c', title: '11월 휴가', body: '', show_from: '2026-11-10', show_until: '2026-11-20' }],
    [{ from: '2026-12-24', to: '2026-12-26' }, { from: '2027-02-06', to: '2027-02-09' }], T),
  label: s.rangeLabel('2026-12-24', '2026-12-26'),
});
""", {})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert got["n"] == ["on", "on", "next", "past"]
    assert got["o"] == ["on", "next", "past", "on"]                  # 12.24 휴가는 12.10 부터, 12.27 은 12.13 부터
    assert got["vis"] == "2027-01-23"
    assert got["bad"] == [False] * 7
    assert got["good"] == {"ok": True, "value": {"title": "연말 휴무 안내", "body": "쉽니다", "show_from": "2026-12-12",
                                                 "show_until": "2026-12-26"}}
    live = [(i["kind"], i["title"], i["status"]) for i in got["tl"]["live"]]
    assert live == [("notice", "연말 휴무 안내", "on"), ("off", "휴가 3일", "on"), ("notice", "1월 예약", "next"),
                    ("off", "휴가 4일", "next")]
    assert [i["title"] for i in got["tl"]["past"]] == ["11월 휴가"]
    assert got["label"] == "12.24(목) ~ 12.26(토)"


# ── API · 화면 ─────────────────────────────────────────────────────────────
def test_api_checks_login_json_and_site_visibility_before_the_server_key():
    src = (WEB / "app" / "api" / "site" / "route.ts").read_text(encoding="utf-8")
    assert "includes('application/json')" in src and "status: 415" in src
    gate = src.index(".from('site_pages').select('tenant_id').eq('tenant_id', tid).maybeSingle()")
    assert src.index("auth.auth.getUser()") < gate < src.index("SUPABASE_SERVICE_ROLE_KEY")     # 보이는지 먼저, 서버 키는 그 뒤
    assert "cleanNotice(b)" in src and "cleanOffDates(" in src
    assert "settings: { ...stored, off_dates: next }" in src                                    # 다른 설정은 그대로
    for a in ("notice.save", "notice.delete", "offdays.show", "off.add", "off.delete"):
        assert f"'{a}'" in src


def test_screen_is_layout_c_behind_login_and_settings_links_only_when_a_site_is_visible():
    page = (WEB / "app" / "site" / "page.tsx").read_text(encoding="utf-8")
    assert "await requireUser()" in page and "if (!pages.length) notFound();" in page
    mgr = (WEB / "app" / "site" / "site-manager.tsx").read_text(encoding="utf-8")
    order = [mgr.index(x) for x in ('className="card site-prev"', 'className="site-acts"', '손님 페이지 일정')]
    assert order == sorted(order)                                                               # 미리보기 → 버튼 → 일정
    assert "손님에게 이렇게 보여요" in mgr and 'role="switch"' in mgr
    settings = (WEB / "app" / "settings" / "page.tsx").read_text(encoding="utf-8")
    assert "supabase.from('site_pages').select('site_url')" in settings and 'href="/site"' in settings
    css = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
    assert "11b. 손님 페이지 관리 (/site)" in css and ".site-card{" in css


# ── 손님 페이지(B안) ───────────────────────────────────────────────────────
def _jwt(role: str) -> str:
    seg = base64.urlsafe_b64encode(json.dumps({"role": role}).encode()).decode().rstrip("=")
    return f"h.{seg}.s"


def test_notice_card_only_with_opt_in_and_a_public_key(monkeypatch):
    data = build.load_yaml(str(ROOT / "designers" / "hayewoni.yaml"))
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.delenv("SUPABASE_ANON_KEY", raising=False)
    assert build.notice_api(data) is None                                                       # 환경 없으면 공지 없이
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co/")
    monkeypatch.setenv("SUPABASE_ANON_KEY", _jwt("service_role"))
    assert build.notice_api(data) is None                                                       # 서비스 키는 절대 안 박는다
    monkeypatch.setenv("SUPABASE_ANON_KEY", _jwt("anon"))
    assert build.notice_api(data) == {"url": "https://abc.supabase.co", "key": _jwt("anon"), "slug": "hayewoni"}
    assert build.notice_api({**data, "notices": False}) is None                                 # 켠 디자이너만


def test_card_sits_under_the_intro_and_draws_text_safely(monkeypatch):
    data = build.load_yaml(str(ROOT / "designers" / "hayewoni.yaml"))
    plain = core.render(data)
    assert "mb-notice" not in plain and ".ntc{" not in plain                                    # 안 켜면 예전과 같은 HTML
    api = {"url": "https://abc.supabase.co", "key": _jwt("anon"), "slug": "hayewoni"}
    ko, en = core.render({**data, "notice_api": api}), core.render({**data, "notice_api": api}, lang="en")
    assert ko.index("</header>") < ko.index('<div id="mb-notice" hidden>') < ko.index('<div class="cta-row')   # 미리 그린 것 없으면 숨김
    cfg = json.loads(re.search(r'<script type="application/json" id="mb-notice-cfg">(.*?)</script>', ko, re.S).group(1))
    assert cfg == {**api, "lang": "ko"}
    assert '"lang": "en"' in en
    js = ko[ko.index('id="mb-notice-cfg"'):]
    assert "/rest/v1/rpc/site_public" in js and "innerHTML" not in js and "textContent" in js
    assert "setTimeout(function(){ if (ctl) ctl.abort(); }, 5000)" in js
    assert "var notices = en ? [] :" in js                                                      # 영어판엔 휴무 날짜만


def test_pages_build_gets_only_the_public_key():
    wf = (ROOT / ".github" / "workflows" / "gh-pages.yml").read_text(encoding="utf-8")
    step = wf[wf.index("- name: 하예원 프로필을 맨 앞으로"):wf.index("actions/upload-pages-artifact")]
    assert "SUPABASE_ANON_KEY: ${{ secrets.SUPABASE_ANON_KEY }}" in step and "SERVICE_ROLE" not in wf
    assert re.search(r"^notices: true", (ROOT / "designers" / "hayewoni.yaml").read_text(encoding="utf-8"), re.M)
