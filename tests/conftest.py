"""테스트 공통 — 빌드(build.py)가 진짜 Supabase 로 나가지 않게.

빌드는 환경에 SUPABASE_URL · 공개 키가 있으면 고친 내용(site_content) · 지금 공지(site_public) · 사진을 읽는다. 테스트는 가짜
주소(https://abc.supabase.co)를 넣고 필요한 것만 가짜로 바꾼다 — 바꾸지 않은 읽기가 진짜로 나가면 CI 가 느려지고 결과가
네트워크에 따라 달라진다(12.12 — site_public 이 그대로 나갔다). 그래서 기본값을 '못 읽음'으로 두고, 쓰는 테스트가 덮어쓴다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture(autouse=True)
def _no_real_supabase_from_build(monkeypatch):
    import build

    monkeypatch.setattr(build, "fetch_site_public", lambda api: (False, None))
