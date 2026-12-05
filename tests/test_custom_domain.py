"""하예원 프로필 커스텀 도메인(2026-12-05, hayewoni.com) — 도메인 맨 앞에 프로필, 옛 주소는 이동 페이지로.

옛 주소 https://yhlee217.github.io/Mirrorball/hayewoni/ 는 네이버 · 인스타 · 인쇄 QR 에 이미 나가 있다. 도메인을 GitHub 에
넣으면 GitHub 이 그 주소를 https://hayewoni.com/hayewoni/ 로 보내므로, 거기 남긴 이동 페이지가 맨 앞으로 보낸다. 이동은
상대 경로라 도메인을 넣기 전(github.io/Mirrorball/)에도 끊기지 않는다.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path
from urllib.parse import urljoin

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import build  # noqa: E402


@pytest.fixture()
def site(tmp_path, monkeypatch):
    """배포와 같은 명령(python build.py --root designers/hayewoni.yaml)을 빈 폴더에서 돌린 결과."""
    (tmp_path / "designers").mkdir()
    shutil.copy(ROOT / "designers" / "hayewoni.yaml", tmp_path / "designers" / "hayewoni.yaml")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["build.py", "--root", "designers/hayewoni.yaml"])
    build.main()
    return tmp_path / "dist"


def test_profile_is_the_domain_front_page(site):
    ko = (site / "index.html").read_text(encoding="utf-8")
    en = (site / "en" / "index.html").read_text(encoding="utf-8")
    assert '<meta property="og:url" content="https://hayewoni.com/">' in ko
    assert '<meta property="og:url" content="https://hayewoni.com/en/">' in en       # 영어판은 영어판 주소
    assert 'class="lang-switch" href="en/"' in ko and 'class="lang-switch" href="../"' in en
    assert "영등포시장역" in ko


def test_old_address_leads_to_the_front_page(site):
    stub = (site / "hayewoni" / "index.html").read_text(encoding="utf-8")
    stub_en = (site / "hayewoni" / "en" / "index.html").read_text(encoding="utf-8")
    assert 'content="0; url=../"' in stub and 'location.replace("../"' in stub
    assert 'content="0; url=../../en/"' in stub_en
    assert '<link rel="canonical" href="https://hayewoni.com/">' in stub and 'name="robots" content="noindex"' in stub
    assert sorted(p.name for p in (site / "hayewoni").iterdir()) == ["en", "index.html"]   # 이동 페이지만 남는다
    # 도메인을 넣은 뒤에도, 넣기 전에도 맞는 곳으로 간다
    assert urljoin("https://hayewoni.com/hayewoni/", "../") == "https://hayewoni.com/"
    assert urljoin("https://yhlee217.github.io/Mirrorball/hayewoni/", "../") == "https://yhlee217.github.io/Mirrorball/"
    assert urljoin("https://hayewoni.com/hayewoni/en/", "../../en/") == "https://hayewoni.com/en/"


def test_only_hayewoni_is_published_with_sitemap_on_the_domain(site):
    assert sorted(p.name for p in site.iterdir() if p.is_dir()) == ["en", "hayewoni"]   # 견본 · 예전 앱 없음
    sitemap = (site / "sitemap.xml").read_text(encoding="utf-8")
    assert "<loc>https://hayewoni.com/</loc>" in sitemap and "<loc>https://hayewoni.com/en/</loc>" in sitemap
    assert "github.io" not in sitemap
    assert "Sitemap: https://hayewoni.com/sitemap.xml" in (site / "robots.txt").read_text(encoding="utf-8")
    qr = site / "qr-profile.svg"
    if qr.exists():                                                                   # segno 가 있을 때
        assert qr.stat().st_size > 0


def test_root_takes_exactly_one_designer(monkeypatch):
    for argv in (["--root"], ["--root", "--all"], ["--root", "a.yaml", "b.yaml"]):
        monkeypatch.setattr(sys, "argv", ["build.py", *argv])
        with pytest.raises(SystemExit):
            build.main()


def test_pages_workflow_builds_only_hayewoni_at_the_root():
    wf = (ROOT / ".github" / "workflows" / "gh-pages.yml").read_text(encoding="utf-8")
    jobs = wf[wf.index("jobs:"):]
    assert "run: python build.py --root designers/hayewoni.yaml" in jobs
    for gone in ("--all", "dist/app", "minji", "CNAME"):
        assert gone not in jobs, gone
    assert "https://hayewoni.com/" in wf[:wf.index("jobs:")]
