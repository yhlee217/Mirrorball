"""토큰 없이 자동 반영(12.12 운영자 '알아서 해주면 안 되니?') — 10분마다 고친 내용이 손님 페이지에 나갔는지 보고 배포.

배포 토큰(GITHUB_PAT → Cloudflare)은 운영자 계정에서만 만들 수 있다. 그래서 GitHub 쪽 예약 워크플로(site-content-check)가
DB 의 고친 시각(site_content.updated_at)과 손님 페이지 content.json 의 updated_at 을 견줘, 다르면 이 저장소의 GITHUB_TOKEN
으로 배포(gh-pages.yml)를 돌린다. 배포 중 · 방금 배포 · 6시간 안 실패면 건너뛴다(메일 · 헛배포가 쌓이지 않게).
아래는 워크플로의 셸을 GitHub 와 같은 bash -eo pipefail 로, curl · gh 를 가짜로 바꿔 돌린다.
"""

from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
WF_PATH = ROOT / ".github" / "workflows" / "site-content-check.yml"
WF = WF_PATH.read_text(encoding="utf-8")
sys.path.insert(0, str(ROOT))

import build  # noqa: E402


def test_runs_every_ten_minutes_with_only_the_repo_token_and_public_key():
    d = yaml.safe_load(WF)
    assert d["on"]["schedule"] == [{"cron": "*/10 * * * *"}] and "workflow_dispatch" in d["on"]
    assert d["permissions"] == {"actions": "write", "contents": "read"}
    assert sorted(set(re.findall(r"secrets\.(\w+)", WF))) == ["GITHUB_TOKEN", "SUPABASE_ANON_KEY", "SUPABASE_URL"]
    assert "SERVICE_ROLE" not in WF
    keep = (ROOT / ".github" / "workflows" / "keepalive.yml").read_text(encoding="utf-8")
    assert "site-content-check.yml" in keep                                                    # 60일 규칙에 꺼지지 않게


def _script() -> str:
    run = yaml.safe_load(WF)["jobs"]["check"]["steps"][0]["run"]
    return run.replace("${{ github.repository }}", "yhlee217/Mirrorball").replace("${{ github.ref_name }}", "main")


def _iso(minutes_ago: float) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


@pytest.fixture()
def fakebin(tmp_path):
    if not shutil.which("jq") or not shutil.which("bash"):
        pytest.skip("jq · bash 가 없다")
    b = tmp_path / "bin"
    b.mkdir()
    return b


NOW = {"today": "2026-12-12", "notices": [], "off": [{"from": "2026-12-24", "to": "2026-12-26"}]}


def _run(fakebin: Path, db: str | None, live: str | None, last: str, db_fails: bool = False,
         pub: object = NOW, shown: object = NOW, pub_fails: bool = False, shown_missing: bool = False):
    """db/live: updated_at(None 이면 칸 없음). pub/shown: 지금 공지 · 휴가 / 페이지에 실린 것. last: '상태 결론 시각'.
    돌린 배포 요청은 calls 파일에 남는다."""
    calls = fakebin.parent / "calls"
    shown_json = json.dumps({**shown, "today": "2026-12-01"} if isinstance(shown, dict) else shown, ensure_ascii=False)
    (fakebin / "curl").write_text(f"""#!/bin/bash
for a in "$@"; do case "$a" in
  *rpc/site_content*) {"exit 22" if db_fails else "true"}; echo '{json.dumps({"content": {}, "updated_at": db})}'; exit 0;;
  *rpc/site_public*) {"exit 22" if pub_fails else "true"}; echo '{json.dumps(pub, ensure_ascii=False)}'; exit 0;;
  *content.json*) echo '{json.dumps({"tagline": "x", **({"updated_at": live} if live is not None else {})})}'; exit 0;;
  *notice.json*) {"exit 22" if shown_missing else "true"}; echo '{shown_json}'; exit 0;;
esac; done
exit 7
""")
    (fakebin / "gh").write_text(f"""#!/bin/bash
if [ "$2" = "-X" ]; then echo "$@" >> {calls}; exit 0; fi
echo '{last}'
""")
    for f in ("curl", "gh"):
        (fakebin / f).chmod(0o755)
    env = {**os.environ, "PATH": f"{fakebin}:{os.environ['PATH']}", "SUPABASE_URL": "https://abc.supabase.co",
           "SUPABASE_ANON_KEY": "k", "GH_TOKEN": "t", "SITE": "https://hayewoni.com/", "SLUG": "hayewoni"}
    r = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", _script()],
                       env=env, capture_output=True, text=True, timeout=30)
    sent = calls.read_text().strip().splitlines() if calls.exists() else []
    return r.returncode, r.stdout, sent


T1, T0 = "2026-12-12T05:00:00+00:00", "2026-12-05T14:31:05+00:00"


@pytest.mark.parametrize("db, live, last, word, deploys", [
    (None, None, f"completed success {_iso(120)}", "새로 바뀐 것 없음", 0),                  # 앱에서 고친 적 없음
    (T1, T1, f"completed success {_iso(120)}", "새로 바뀐 것 없음", 0),                       # 이미 나감
    (T1, T0, f"completed success {_iso(120)}", "배포를 돌렸다", 1),                           # 새로 고침 → 배포
    (T1, None, f"completed success {_iso(120)}", "배포를 돌렸다", 1),                         # 예전 페이지(시각 없음)도
    (T1, T0, f"in_progress null {_iso(1)}", "배포가 도는 중", 0),
    (T1, T0, f"completed success {_iso(5)}", "방금 배포됨", 0),                               # 캐시가 따라잡게
    (T1, T0, f"completed failure {_iso(60)}", "6시간 안에 배포가 실패했다", 0),               # 실패 메일이 쌓이지 않게
    (T1, T0, f"completed failure {_iso(60 * 7)}", "배포를 돌렸다", 1),                        # 6시간 지나면 다시
])
def test_decides_when_to_deploy(fakebin, db, live, last, word, deploys):
    code, out, sent = _run(fakebin, db, live, last)
    assert code == 0 and word in out, out
    assert len(sent) == deploys
    if deploys:
        assert sent[0] == "api -X POST repos/yhlee217/Mirrorball/actions/workflows/gh-pages.yml/dispatches -f ref=main"


@pytest.mark.parametrize("kw, word, deploys", [
    ({"pub": {**NOW, "notices": [{"title": "연말 휴무 안내", "body": "", "from": "2026-12-12", "until": "2026-12-26"}]}},
     "배포를 돌렸다(공지 · 휴무)", 1),                                                       # 공지가 새로 생김
    ({"pub": {**NOW, "off": []}}, "배포를 돌렸다(공지 · 휴무)", 1),                            # 휴가가 끝나 내려감
    ({"shown_missing": True}, "배포를 돌렸다(공지 · 휴무)", 1),                                # 예전 페이지(notice.json 없음)
    ({"pub_fails": True}, "새로 바뀐 것 없음", 0),                                             # 공지를 못 읽으면 건드리지 않는다
    ({}, "새로 바뀐 것 없음", 0),                                                              # 날짜(today)만 달라도 같다
])
def test_notice_changes_also_redeploy(fakebin, kw, word, deploys):
    code, out, sent = _run(fakebin, T1, T1, f"completed success {_iso(120)}", **kw)
    assert code == 0 and word in out, out
    assert len(sent) == deploys


def test_unreadable_db_is_not_a_failure(fakebin):
    code, out, sent = _run(fakebin, T1, T0, f"completed success {_iso(120)}", db_fails=True)
    assert code == 0 and "DB 를 못 읽음" in out and sent == []


def test_build_puts_the_db_time_into_content_json(tmp_path, monkeypatch):
    anon = "h." + base64.urlsafe_b64encode(json.dumps({"role": "anon"}).encode()).decode().rstrip("=") + ".s"
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", anon)
    (tmp_path / "designers").mkdir()
    shutil.copy(ROOT / "designers" / "hayewoni.yaml", tmp_path / "designers" / "hayewoni.yaml")
    monkeypatch.chdir(tmp_path)
    snap = build.content_snapshot(build.load_yaml("designers/hayewoni.yaml"))
    content = {k: v for k, v in snap.items() if k not in ("view", "updated_at")}
    monkeypatch.setattr(build, "fetch_site_content", lambda api: {**content, "_updated_at": T1})
    monkeypatch.setattr(sys, "argv", ["build.py", "--root", "designers/hayewoni.yaml"])
    build.main()
    published = json.loads((tmp_path / "dist" / "content.json").read_text(encoding="utf-8"))
    assert published["updated_at"] == T1                                                      # 다음 확인 때 '이미 나감'
    assert "_updated_at" not in published and "_content_updated_at" not in published


def test_app_says_it_will_be_reflected_automatically():
    edit = (ROOT / "web" / "app" / "site" / "content" / "content-edit.tsx").read_text(encoding="utf-8")
    # 12.12 실측: 이 저장소의 GitHub 예약은 하루 14시간쯤 늦게 돈다(sync-health 01:07 → 15~16시 UTC) — '10~30분'은 거짓말
    assert "늦으면 반나절" in edit and "10~30분" not in edit and "다음 배포 때" not in edit
    mgr = (ROOT / "web" / "app" / "site" / "site-manager.tsx").read_text(encoding="utf-8")
    assert "GitHub 가 알아서 반영(늦으면 반나절)" in mgr
