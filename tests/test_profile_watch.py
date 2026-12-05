"""매일 감시 — 손님용 프로필 도메인(2026-12-05 hayewoni.com): 열리는지 · https 인증서 · 도메인 만료.

도메인이 만료되거나(가비아 자동 연장이 안 돎) DNS · GitHub Pages 설정이 깨지면 손님에게 프로필이 안 열린다. 매일 감시가
손님처럼 열어 보고, 인증서 · 도메인 만료가 다가오면 미리 실패 메일로 알린다. 날짜를 못 읽는 건 알림만 — 열리는지가 먼저다.
"""

from __future__ import annotations

import datetime as dt
import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("sync_health_check", ROOT / "scripts" / "sync_health_check.py")
shc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(shc)

URL = "https://hayewoni.com/"
NOW = dt.datetime(2026, 12, 5, 1, 0, tzinfo=dt.timezone.utc)
EXP = dt.datetime(2027, 12, 5, 6, 0, tzinfo=dt.timezone.utc)
OK_PAGE = {"status": 200, "og_url": URL, "error": None}
DOWN = {"status": None, "og_url": None, "error": "URLError: [Errno -2] Name or service not known"}
MB = 1048576


def ev(page=OK_PAGE, cert=89.0, expiry=EXP):
    return shc.evaluate_profile(URL, page, cert, expiry, NOW)


def test_healthy_profile_is_green_with_a_one_line_summary():
    bad, warn, summary = ev()
    assert bad == [] and warn == []
    assert summary == "열림 · 인증서 89일 남음 · 도메인 2027-12-05까지(365일)"


@pytest.mark.parametrize("page, word", [
    (DOWN, "열리지 않는다"),
    ({"status": 404, "og_url": None, "error": "HTTP 404"}, "열리지 않는다"),
    ({"status": 200, "og_url": None, "error": None}, "프로필이 아니다"),                     # 만료 뒤 등록 업체 안내 페이지
    ({"status": 200, "og_url": "https://other.example/", "error": None}, "프로필이 아니다"),
])
def test_profile_not_opening_or_not_ours_fails(page, word):
    bad, _, summary = ev(page=page)
    assert len(bad) == 1 and word in bad[0] and summary.startswith("안 열림")


def test_certificate_renewal_stuck_fails_from_14_days():
    assert ev(cert=15.0)[0] == []
    bad = ev(cert=14.0)[0]
    assert len(bad) == 1 and "인증서" in bad[0] and "GitHub" in bad[0]


def test_domain_expiry_warns_from_30_and_fails_from_14_days():
    assert ev(expiry=NOW + dt.timedelta(days=31))[:2] == ([], [])
    bad, warn, _ = ev(expiry=NOW + dt.timedelta(days=30))
    assert bad == [] and len(warn) == 1 and "자동 연장" in warn[0]
    bad, warn, _ = ev(expiry=NOW + dt.timedelta(days=14))
    assert len(bad) == 1 and "가비아에서 연장" in bad[0] and warn == []


def test_unreadable_certificate_or_expiry_only_warns():
    bad, warn, summary = ev(cert=None, expiry=None)
    assert bad == [] and len(warn) == 2
    assert summary == "열림 · 인증서 ? · 도메인 만료일 ?"


def test_rdap_expiry_and_registry_address():
    doc = {"events": [{"eventAction": "registration", "eventDate": "2026-12-05T06:00:00Z"},
                      {"eventAction": "expiration", "eventDate": "2027-12-05T06:00:00Z"}]}
    assert shc.rdap_expiry(doc) == EXP and shc.rdap_expiry({}) is None
    assert shc.rdap_url("hayewoni.com") == "https://rdap.verisign.com/com/v1/domain/hayewoni.com"
    assert shc.rdap_url("hayewoni.kr") == "https://rdap.org/domain/hayewoni.kr"


def run(monkeypatch, capsys, profile_url: str | None, pages=(OK_PAGE,), cert=89.0, days=365):
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", "anon")
    monkeypatch.setenv("COLLECT_PAUSED", "2026-11-23")
    for k in ("PROFILE_URL", "DOMAIN_WARN_DAYS", "DOMAIN_FAIL_DAYS", "DB_WARN_MB", "DB_LIMIT_MB", "ALERT_WEBHOOK",
              "STALE_DAYS", "BACKUP_REQUIRED_SINCE"):
        monkeypatch.delenv(k, raising=False)
    if profile_url:
        monkeypatch.setenv("PROFILE_URL", profile_url)
    rows = [{"slug": "hayewoni", "last_ok": "2026-10-21T07:08:55+00:00", "last_attempt": "2026-10-21T07:08:55+00:00",
             "days_since": 45.0}]
    answers = {"sync_health": rows, "ops_health": [], "ops_db_size": [{"part": "total", "bytes": 30 * MB}],
               "ops_speed": [], "ops_usage": [], "ops_csp": []}
    monkeypatch.setattr(shc, "fetch", lambda url, key, fn="sync_health": answers[fn])
    seen: list[str] = []
    queue = list(pages)

    def probe(u):
        seen.append(u)
        return queue.pop(0) if len(queue) > 1 else queue[0]

    monkeypatch.setattr(shc, "probe_page", probe)
    monkeypatch.setattr(shc, "cert_days_left", lambda host, now: cert)
    monkeypatch.setattr(shc, "domain_expiry", lambda d: dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=days, hours=1))
    monkeypatch.setattr(shc.time, "sleep", lambda s: None)
    code = shc.main()
    return code, capsys.readouterr().out, seen


def test_watch_stays_green_and_prints_the_profile_line(monkeypatch, capsys):
    code, out, seen = run(monkeypatch, capsys, URL)
    assert code == 0 and seen == [URL]
    assert f"손님용 프로필 — {URL}\n  열림 · 인증서 89일 남음 · 도메인 " in out and "정상 — 모두 기준 안입니다." in out


def test_profile_down_fails_the_watch_with_what_to_check(monkeypatch, capsys):
    code, out, seen = run(monkeypatch, capsys, URL, pages=(DOWN,))
    assert code == 1 and seen == [URL, URL]                                          # 한 번 더 열어 본 뒤
    assert "X 손님용 프로필 — https://hayewoni.com/ 이 열리지 않는다" in out
    assert "가비아: 도메인 만료일 · 자동 연장" in out and "Settings → Pages 에 hayewoni.com" in out


def test_a_blip_is_retried_once(monkeypatch, capsys):
    code, _, seen = run(monkeypatch, capsys, URL, pages=(DOWN, OK_PAGE))
    assert code == 0 and seen == [URL, URL]


def test_domain_about_to_expire_fails_the_watch(monkeypatch, capsys):
    code, out, _ = run(monkeypatch, capsys, URL, days=10)
    assert code == 1 and "가비아에서 연장하세요" in out


def test_no_profile_url_no_profile_check(monkeypatch, capsys):
    code, out, seen = run(monkeypatch, capsys, None)
    assert code == 0 and seen == [] and "손님용 프로필" not in out


def test_workflow_watches_the_published_profile_address():
    wf = (ROOT / ".github" / "workflows" / "sync-health.yml").read_text(encoding="utf-8")
    watched = re.search(r"PROFILE_URL: '([^']+)'", wf).group(1)
    published = re.search(r'^site_url: "([^"]+)"', (ROOT / "designers" / "hayewoni.yaml").read_text(encoding="utf-8"),
                          re.M).group(1)
    assert watched == published == URL
