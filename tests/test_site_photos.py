"""손님 페이지 사진 — 프로필 · 작업 사진(개선 계획 v18, 12.5 운영자 요청 '왜 사진 등록은 못 해?').

앱 '내용 고치기'에서 고른 사진을 폰에서 줄여(긴 쪽 1600px JPEG, 사진 속 정보 지움) site-photos 버킷(0031)에 올리고, 배포가
공개 주소로 받아 hayewoni.com 안(img/)에 싣는다. 올리기는 앱 서버만(출처 · 로그인 · 그 매장 손님 페이지 권한 확인 뒤 서버 키).
사진을 못 받으면 배포를 멈춘다. 작업 사진이 생기면 손님에게 보이던 준비 문구('※ 발행 시 …')가 사진 격자로 바뀐다.
"""

from __future__ import annotations

import base64
import json
import re
import shutil
import sys
from pathlib import Path

import pytest

from tsnode import run_ts

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(ROOT))

import build  # noqa: E402

SQL = (ROOT / "supabase" / "migrations" / "0031_site_photos.sql").read_text(encoding="utf-8")
P1 = "hayewoni/11111111-2222-4333-8444-555555555555.jpg"
P2 = "hayewoni/aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee.jpg"
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 64


def _anon() -> str:
    return "h." + base64.urlsafe_b64encode(json.dumps({"role": "anon"}).encode()).decode().rstrip("=") + ".s"


def test_bucket_is_public_read_small_photos_and_has_no_public_write():
    assert "insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)" in SQL
    assert "values ('site-photos', 'site-photos', true, 3145728, array['image/jpeg', 'image/webp', 'image/png'])" in SQL
    assert "on conflict (id) do update" in SQL
    assert "create policy" not in SQL                                                     # 쓰기는 앱 서버(서버 키)만


def test_content_rules_accept_only_our_photo_paths():
    got = run_ts(["lib/site-content.ts"], """
const s = require('./site-content.js');
const base = D.base;
const ok = s.cleanContent({ ...base, photo: D.p1, photos: [{ img: D.p2, caption: ' 레이어드컷 ', caption_en: 'Layered cut' }, { img: D.p1, caption: '' }] });
const bad = [
  { ...base, photo: 'https://evil.example/x.jpg' },
  { ...base, photo: '../other/11111111-2222-4333-8444-555555555555.jpg' },
  { ...base, photos: [{ img: 'hayewoni/x.jpg', caption: '' }] },
  { ...base, photos: Array(10).fill({ img: D.p1, caption: '' }) },
  { ...base, photos: [{ img: D.p1, caption: 'x'.repeat(41) }] },
].map((x) => s.cleanContent(x).ok);
out({ ok: ok.ok, photo: ok.value.photo, photos: ok.value.photos, bad,
      paths: s.photoPaths(ok.value), url: s.photoUrl('https://abc.supabase.co/', D.p1),
      none: s.cleanContent({ ...base, photo: '' }).value.photo === undefined });
""", {"base": {k: v for k, v in build.content_snapshot(build.load_yaml(str(ROOT / "designers" / "hayewoni.yaml"))).items()
                if k not in ("view", "updated_at")}, "p1": P1, "p2": P2})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert got["ok"] and got["photo"] == P1 and got["none"]
    assert got["photos"] == [{"img": P2, "caption": "레이어드컷", "caption_en": "Layered cut"}, {"img": P1, "caption": ""}]
    assert got["bad"] == [False] * 5
    assert got["paths"] == [P1, P2, P1]
    assert got["url"] == f"https://abc.supabase.co/storage/v1/object/public/site-photos/{P1}"


def test_upload_route_checks_origin_login_file_and_site_before_the_server_key():
    src = (WEB / "app" / "api" / "site" / "photo" / "route.ts").read_text(encoding="utf-8")
    order = [src.index(x) for x in ("if (!sameSite(request))", "auth.auth.getUser()",
                                    "file.size > MAX_BYTES", "sniff(new Uint8Array(", ".from('site_pages').select('tenant_id')",
                                    "SUPABASE_SERVICE_ROLE_KEY", ".storage.from(PHOTO_BUCKET).upload(")]
    assert order == sorted(order)
    gate = src[src.index("function sameSite("):src.index("export async function POST")]
    assert "new URL(origin).host === host" in gate and "request.url)" not in gate              # 실행 환경이 다시 적은 주소는 안 본다
    assert "export function sameSite" not in src                                                # 라우트 파일은 정해진 이름만 내보낸다
    assert "upsert: false" in src and "crypto.randomUUID()" in src and "/^[a-z0-9_-]{1,40}$/.test(slug)" in src
    shrink = (WEB / "lib" / "photo-shrink.ts").read_text(encoding="utf-8")
    assert "SHRINK_MAX = 1600" in shrink and "'image/jpeg', quality" in shrink


def test_editor_uploads_from_the_page_itself_with_a_consent_note():
    edit = (WEB / "app" / "site" / "content" / "content-edit.tsx").read_text(encoding="utf-8")
    assert 'aria-label="프로필 사진 바꾸기"' in edit and 'type="file" accept="image/*" multiple' in edit
    assert "await shrinkPhoto(file)" in edit and "fetch('/api/site/photo'" in edit
    assert "손님 얼굴이 나온 사진은 그 손님이 동의한 것만" in edit
    assert "photos: out.value.photos ?? []" in edit                                       # 비어도 보낸다(예전 화면과 가른다)
    css = (WEB / "app" / "globals.css").read_text(encoding="utf-8")
    assert ".pe-pho{display:grid;grid-template-columns:repeat(3,1fr)" in css                 # 손님 화면과 같은 3칸
    assert 'className="pe-ph-edit"' in edit and "<Tools i={sel} n={photos.length} what=\"사진\" flat" in edit


def _build(tmp_path, monkeypatch, content, photo_bytes=JPEG, fail: str | None = None):
    monkeypatch.setenv("SUPABASE_URL", "https://abc.supabase.co")
    monkeypatch.setenv("SUPABASE_ANON_KEY", _anon())
    (tmp_path / "designers").mkdir()
    shutil.copy(ROOT / "designers" / "hayewoni.yaml", tmp_path / "designers" / "hayewoni.yaml")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(build, "fetch_site_content", lambda api: content)

    def fake_photo(api, path):
        if path == fail:
            raise build.ContentError("못 받음")
        return photo_bytes

    monkeypatch.setattr(build, "fetch_photo", fake_photo)
    monkeypatch.setattr(sys, "argv", ["build.py", "--root", "designers/hayewoni.yaml"])
    build.main()
    return tmp_path / "dist"


def _content(**over):
    base = build.content_snapshot(build.load_yaml(str(ROOT / "designers" / "hayewoni.yaml")))
    base.pop("view")
    return {**base, **over}


def test_photos_are_carried_into_the_site_and_replace_the_placeholder(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch, _content(photo=P1, photos=[{"img": P2, "caption": "레이어드컷", "caption_en": "Layered cut"},
                                                                    {"img": P1, "caption": "뿌리펌"}]))
    assert (dist / "img" / P1.split("/")[1]).read_bytes() == JPEG and (dist / "img" / P2.split("/")[1]).exists()
    ko = (dist / "index.html").read_text(encoding="utf-8")
    en = (dist / "en" / "index.html").read_text(encoding="utf-8")
    src1 = f"https://hayewoni.com/img/{P1.split('/')[1]}"
    assert f'<img class="ava" src="{src1}"' in ko and f'<meta property="og:image" content="{src1}">' in ko
    assert '<div class="pho-gal" data-close="닫기"' in ko and "<figcaption>레이어드컷</figcaption>" in ko and "<figcaption>뿌리펌</figcaption>" in ko
    # 누르면 크게(12.6 운영자 요청 '여러 칸은 좋은데 선택해서 확대해서 볼 수 있게') — 사진마다 버튼, 영어판은 영어 이름표
    assert ko.count('class="pho-open"') == 2 and 'aria-label="사진 크게 보기: 레이어드컷"' in ko
    assert 'data-close="Close"' in en and 'aria-label="View photo: Layered cut"' in en
    js = ko[ko.index("/* 작업 사진 크게 보기"):]
    js = js[:js.index("</script>")]
    for part in ("e.key === 'Escape'", "touchstart", "Math.abs(dx) > 40", "aria-modal", "textContent = items[cur].cap"):
        assert part in js, part
    assert "innerHTML" not in js
    assert ".pho-gal{display:grid;grid-template-columns:repeat(3,1fr)" in ko and "aspect-ratio:3/4;object-fit:cover" in ko
    assert "※ 발행 시" not in ko                                                           # 준비 문구가 사진으로 바뀐다
    assert "<figcaption>Layered cut</figcaption>" in en and "<figcaption>뿌리펌</figcaption>" in en   # 영어 없으면 한국어 그대로
    assert "_site_photo" not in ko


def test_without_photos_the_page_is_unchanged(tmp_path, monkeypatch):
    dist = _build(tmp_path, monkeypatch, _content())
    ko = (dist / "index.html").read_text(encoding="utf-8")
    assert "naverbooking-phinf.pstatic.net" in ko and "pho-gal" not in ko and "※ 발행 시" in ko
    assert not (dist / "img").exists()


@pytest.mark.parametrize("case", ["download", "bad-path"])
def test_photo_problems_stop_the_deploy(tmp_path, monkeypatch, case):
    """못 받으면 · 우리 버킷 경로가 아니면 배포를 멈춘다(사진이 아닌 파일은 fetch_photo 가 거른다 — 아래 테스트)."""
    content = _content(photo=P1) if case == "download" else _content(photo="elsewhere/x.jpg")
    with pytest.raises(SystemExit):
        _build(tmp_path, monkeypatch, content, fail=P1 if case == "download" else None)
    assert not (tmp_path / "dist" / "index.html").exists()


def test_fetch_photo_checks_bytes(monkeypatch):
    class R:
        def __init__(self, body):
            self.body = body

        def read(self, n):
            return self.body[:n]

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    seen = []
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: (seen.append(req.full_url), R(JPEG))[1])
    assert build.fetch_photo({"url": "https://abc.supabase.co"}, P1) == JPEG
    assert seen == [f"https://abc.supabase.co/storage/v1/object/public/site-photos/{P1}"]
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout: R(b"GIF89a....."))
    with pytest.raises(build.ContentError):
        build.fetch_photo({"url": "https://abc.supabase.co"}, P1)
    assert re.fullmatch(build.PHOTO_PATH, P1)
