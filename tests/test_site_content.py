"""손님 페이지 내용 고치기(개선 계획 v18 P1, 2026-12-05) — 앱에서 고치면 배포가 YAML 위에 덮어 1~3분 뒤 반영.

고친 내용은 DB(0030 site_pages.content)에 있고, 배포(build.py)가 공개 함수(site_content)로 읽어 고친 칸만 덮는다. 못 읽으면
배포를 멈춘다 — 고친 내용이 예전 YAML 로 되돌아간 페이지가 나가지 않게. 0030 전(함수 없음 — 404)엔 YAML 그대로.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from tsnode import run_ts

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

YAML = build.load_yaml(str(ROOT / "designers" / "hayewoni.yaml"))
SNAP = build.content_snapshot(YAML)


def _anon() -> str:
    return "h." + base64.urlsafe_b64encode(json.dumps({"role": "anon"}).encode()).decode().rstrip("=") + ".s"


# ── 앱 기준(lib/site-content) ─────────────────────────────────────────────
def test_clean_content_accepts_todays_page_and_rejects_bad_input():
    got = run_ts(["lib/site-content.ts"], """
const s = require('./site-content.js');
const ok = s.cleanContent(D.snap);
const bad = [
  { ...D.snap, booking_url: 'http://naver.me/x' },
  { ...D.snap, booking_url: 'javascript:alert(1)' },
  { ...D.snap, instagram: 'hay ewoni' },
  { ...D.snap, tagline: '' },
  { ...D.snap, specialties: [] },
  { ...D.snap, specialties: [{ name: '', desc: '설명만' }] },
  { ...D.snap, faq: [{ q: '질문만', a: '' }] },
  { ...D.snap, about: Array(9).fill('한 줄') },
  { ...D.snap, en: { ...D.snap.en, tagline: '' } },
].map((x) => s.cleanContent(x).ok);
const trimmed = s.cleanContent({ ...D.snap, instagram: '@hayewoni', faq: [...D.snap.faq, { q: ' ', a: '' }],
                                 en_check: ['faq', 'nope', 'faq'] });
const before = ok.value;
const after = { ...before, faq: [...before.faq, { q: '새 질문', a: '답' }] };
out({ ok: ok.ok, same: JSON.stringify(ok.value) === JSON.stringify(D.snap), bad,
      ig: trimmed.value.instagram, faqN: trimmed.value.faq.length, check: trimmed.value.en_check,
      mark: s.markEnCheck(before, after, ['tagline']) });
""", {"snap": {k: v for k, v in SNAP.items() if k not in ("view", "updated_at")}})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert got["ok"] and got["same"]                                          # 지금 페이지 내용은 그대로 통과
    assert got["bad"] == [False] * 9
    assert got["ig"] == "hayewoni" and got["faqN"] == len(SNAP["faq"]) and got["check"] == ["faq"]
    assert got["mark"] == ["tagline", "faq"]


def test_deploy_dispatch_only_with_a_token_and_to_the_pages_workflow():
    got = run_ts(["lib/site-deploy.ts"], """
const { dispatchDeploy } = require('./site-deploy.js');
const calls = [];
globalThis.fetch = async (url, init) => { calls.push({ url, init }); return { status: D.status }; };
(async () => {
  const none = await dispatchDeploy({});
  const yes = await dispatchDeploy({ GITHUB_DEPLOY_TOKEN: 't0k' });
  out({ none, yes, n: calls.length, url: calls[0].url, auth: calls[0].init.headers.Authorization,
        body: JSON.parse(calls[0].init.body) });
})();
""", {"status": 204})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert got["none"] is False and got["yes"] is True and got["n"] == 1
    assert got["url"] == "https://api.github.com/repos/yhlee217/Mirrorball/actions/workflows/gh-pages.yml/dispatches"
    assert got["auth"] == "Bearer t0k" and got["body"] == {"ref": "claude/charming-planck-hmgazi"}


# ── 배포(build.py) ─────────────────────────────────────────────────────────
@pytest.fixture()
def site_env(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", _anon())


def _build(tmp_path, monkeypatch, content=None, error: Exception | None = None):
    (tmp_path / "designers").mkdir()
    shutil.copy(ROOT / "designers" / "hayewoni.yaml", tmp_path / "designers" / "hayewoni.yaml")
    monkeypatch.chdir(tmp_path)

    def fake(api):
        assert api == {"url": "https://abc.supabase.co", "key": _anon(), "slug": "hayewoni"}
        if error:
            raise error
        return content

    monkeypatch.setattr(build, "fetch_site_content", fake)
    monkeypatch.setattr(sys, "argv", ["build.py", "--root", "designers/hayewoni.yaml"])
    build.main()
    return tmp_path / "dist"


def test_edited_fields_override_yaml_and_content_json_follows(tmp_path, monkeypatch, site_env):
    edited = json.loads(json.dumps(SNAP))
    edited["faq"][5]["a"] = "영등포시장역에서 도보로 가까운 포레나영등포 상가동(살롱톤)에 있습니다."
    edited["tagline"] = "새 소개 문구"
    edited["en"]["location"]["directions"] = "Two minutes from Yeongdeungpo Market Station."
    dist = _build(tmp_path, monkeypatch, content=edited)
    ko = (dist / "index.html").read_text(encoding="utf-8")
    en = (dist / "en" / "index.html").read_text(encoding="utf-8")
    assert "새 소개 문구" in ko and "영등포시장역에서 도보로 가까운 포레나영등포" in ko
    assert "영등포구청역에서 도보로 가까운" not in ko                                  # FAQ 도 JSON-LD 도 새 답
    assert "Two minutes from Yeongdeungpo Market Station." in en
    assert json.loads((dist / "content.json").read_text(encoding="utf-8")) == edited
    assert "Hayewoni" in ko and "salon" not in edited                                 # 이름 · 매장은 YAML 그대로


def test_never_edited_or_before_0030_keeps_yaml(tmp_path, monkeypatch, site_env):
    dist = _build(tmp_path, monkeypatch, content=None)
    assert json.loads((dist / "content.json").read_text(encoding="utf-8")) == SNAP


@pytest.mark.parametrize("err", [build.ContentError("HTTP 503"), None])
def test_unreadable_or_malformed_content_stops_the_deploy(tmp_path, monkeypatch, site_env, err):
    with pytest.raises(SystemExit):
        _build(tmp_path, monkeypatch, content={"tagline": "", "specialties": "x"} if err is None else None, error=err)
    assert not (tmp_path / "dist" / "index.html").exists()                          # 배포할 맨 앞 페이지가 없다


def _serve(code: int, body: object):
    class H(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            out = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, {"url": f"http://127.0.0.1:{srv.server_address[1]}", "key": "k", "slug": "hayewoni"}


def test_fetch_reads_content_and_treats_404_as_not_yet():
    for code, body, want in ((200, {"content": {"tagline": "x"}, "updated_at": "2026-12-05T14:31:05+00:00"},
                              {"tagline": "x", "_updated_at": "2026-12-05T14:31:05+00:00"}),
                             (200, None, None), (200, {"content": None}, None),
                             (404, {"code": "PGRST202"}, None)):
        srv, api = _serve(code, body)
        try:
            assert build.fetch_site_content(api) == want
        finally:
            srv.shutdown()
    srv, api = _serve(503, {"message": "paused"})
    try:
        with pytest.raises(build.ContentError):
            build.fetch_site_content(api)
    finally:
        srv.shutdown()


# ── API · 화면 ─────────────────────────────────────────────────────────────
def test_save_checks_input_writes_with_the_users_rights_then_dispatches():
    src = (WEB / "app" / "api" / "site" / "route.ts").read_text(encoding="utf-8")
    body = src[src.index("case 'content.save'"):src.index("default:")]
    upd = body.index("auth.from('site_pages').update({ content: next })")                   # 고친 내용은 로그인한 계정 권한으로
    assert body.index("cleanContent(b.content)") < body.index("p.startsWith(`${slug}/`)") < upd < body.index("dispatchDeploy()")
    assert "admin.from('site_pages')" not in body
    assert upd < body.index(".storage.from(PHOTO_BUCKET).remove(gone)")                        # 안 쓰게 된 사진은 저장 뒤에 지운다
    assert "if (!('photos' in raw) && old?.photos?.length) next.photos = old.photos;" in body   # 예전 화면이 사진을 지우지 않게
    assert "if (published)" in body and "publish_requested_at" in body


def test_no_fetch_cache_option_in_app_code():
    """Cloudflare 실행 환경(web/wrangler.toml compatibility_date 2024-11-01)은 fetch 의 cache 칸을 모르고 예외를 던진다 —
    '내용 고치기'가 첫 내용(content.json)을 못 읽어 열리지 않았다(12.5). Node(next start) 시험에선 안 잡혀 여기서 막는다."""
    import re

    assert 'compatibility_date = "2024-11-01"' in (WEB / "wrangler.toml").read_text(encoding="utf-8")
    hits = [f"{p.relative_to(WEB)}:{i}" for base in ("app", "lib") for p in (WEB / base).rglob("*.ts*")
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if re.search(r"\bcache:\s*['\"]", line)]
    assert hits == []


def test_editor_files_are_not_ignored_by_git():
    """.gitignore 의 content/ 가 화면 코드(web/app/site/content)를 삼켜 커밋에서 빠진 적이 있다(12.5)."""
    import subprocess

    if not shutil.which("git"):
        pytest.skip("git 이 없다")
    files = ["web/app/site/content/page.tsx", "web/app/site/content/content-edit.tsx"]
    r = subprocess.run(["git", "check-ignore", *files], cwd=ROOT, capture_output=True, text=True)
    assert r.stdout.strip() == ""                                                       # 하나도 무시되지 않는다


def test_editor_looks_like_the_customer_page():
    """12.5 운영자 요청 — 손님 화면과 같은 모양 · 순서에서 점선 칸만 고친다. 글자는 손님 화면(core.UI)과 같아야 한다."""
    import core

    edit = (WEB / "app" / "site" / "content" / "content-edit.tsx").read_text(encoding="utf-8")
    order = [edit.index(x) for x in ('className="pe-h"', 'className="pe-cta"', '"pe-eye">Specialties', '"pe-eye">About',
                                     '"pe-eye">Portfolio', '"pe-eye">FAQ', '"pe-eye">Location', 'className="pe-f"')]
    assert order == sorted(order)                                                        # 템플릿과 같은 순서
    tpl = (ROOT / "templates" / "profile.html.j2").read_text(encoding="utf-8")
    t_order = [tpl.index(x) for x in ("<header", 'class="cta-row', ">Specialties<", ">About<", ">Portfolio<", ">FAQ<", ">Location<", "<footer")]
    assert t_order == sorted(t_order)
    for lang in ("ko", "en"):
        block = edit[edit.index(f"  {lang}: {{"):]
        block = block[:block.index("},")]
        for k, val in re.findall(r"(\w+): '([^']*)'", block):
            assert core.UI[lang][k] == val, (lang, k)
    css = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
    for rule in (".pe-name{font-weight:700;font-size:15.5px}", ".pe-q{font-weight:600;font-size:15px}",
                 ".pe-wrap h2{", ".pe-in{"):
        assert rule in css, rule
    assert "font-size:15.5px" in tpl and ".faq .q{font-weight:600;font-size:15px;" in tpl                  # 같은 값
    assert set(SNAP["view"]) == {"display_name", "korean_name", "role", "salon", "portfolio_labels", "en"}


def test_editor_and_old_profile_pages_point_to_one_place():
    page = (WEB / "app" / "site" / "content" / "page.tsx").read_text(encoding="utf-8")
    assert "await requireUser()" in page and "if (!pages.length) notFound();" in page
    assert "page.site_url + 'content.json'" in page                                     # 처음엔 지금 페이지 내용에서 시작
    edit = (WEB / "app" / "site" / "content" / "content-edit.tsx").read_text(encoding="utf-8")
    assert "markEnCheck(initial, c, initial.en_check ?? [])" in edit and "확인했어요" in edit
    assert "action: 'content.save'" in edit
    mgr = (WEB / "app" / "site" / "site-manager.tsx").read_text(encoding="utf-8")
    assert "내용 고치기" in mgr and "'/site/content'" in mgr
    prof = (WEB / "app" / "profile" / "page.tsx").read_text(encoding="utf-8")
    assert "if (site) redirect('/site/content');" in prof
    pub = (WEB / "app" / "p" / "[slug]" / "page.tsx").read_text(encoding="utf-8")
    assert "redirect((site as { site_url: string }).site_url)" in pub
    assert build.EDIT_KEYS == ("tagline", "specialties", "about", "faq", "booking_url", "instagram")
    assert "editable: true" in (ROOT / "designers" / "hayewoni.yaml").read_text(encoding="utf-8")
