"""AI 비서 연결(MCP, 12.12 운영자 '메타 뮤즈와 연동' 3번) — 뮤즈 · Claude 같은 비서에게 공지 · 휴무를 말로 맡긴다.

앱 '손님 페이지'에서 연결 주소(https://(앱)/api/mcp/{열쇠})를 만들어 비서의 커넥터에 붙인다. 열쇠는 한 번만 보이고 DB(0032)엔
sha256 만. 비서가 할 수 있는 건 공지 보기 · 올리기 · 지우기, 휴가 넣기 · 빼기 — 공개 페이지에 나가는 것뿐(손님 정보 · 통계 ·
내용 고치기 · 사진 도구는 없다). 주고받는 말은 MCP(JSON-RPC 2.0, Streamable HTTP 의 단순한 꼴).
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tsnode import run_ts

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
SQL = (ROOT / "supabase" / "migrations" / "0032_site_connectors.sql").read_text(encoding="utf-8")
ROUTE = (WEB / "app" / "api" / "mcp" / "[key]" / "route.ts").read_text(encoding="utf-8")


def test_keys_table_keeps_only_hashes_and_is_read_only_for_the_app():
    assert "if to_regclass('public.site_pages') is null" in SQL                                      # 0030 먼저
    assert "key_hash     text not null unique check (key_hash ~ '^[0-9a-f]{64}$')" in SQL
    assert "alter table public.site_connector_keys enable row level security" in SQL
    assert "tenant_id in (select current_tenant_ids()) or public.ops_is_reader()" in SQL
    assert "revoke all on public.site_connector_keys from anon, authenticated" in SQL
    grant = re.search(r"grant select \(([^)]*)\) on public.site_connector_keys to authenticated", SQL).group(1)
    assert "key_hash" not in grant                                                                    # 해시도 안 보인다
    assert not re.search(r"grant (insert|update|delete|all)[^;]*site_connector_keys", SQL)          # 만들기 · 끊기는 앱 서버만


FAKE_OPS = """
const s = require('./site.js');
const calls = [];
let notices = [{ id: '11111111-2222-4333-8444-555555555555', title: '연말 휴무 안내', body: '', show_from: '2026-12-10', show_until: '2026-12-26' }];
let off = [{ from: '2026-12-24', to: '2026-12-26' }];
const ops = {
  siteUrl: 'https://hayewoni.com/', today: '2026-12-13',
  async schedule() { return { notices, off, showOff: true }; },
  async addNotice(v) { calls.push(['addNotice', v]); return 'aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee'; },
  async deleteNotice(id) { calls.push(['deleteNotice', id]); return id === notices[0].id; },
  async addOff(from, to) { calls.push(['addOff', from, to]); return [...off, { from, to }]; },
  async removeOff(from) { calls.push(['removeOff', from]); return from === '2026-12-24'; },
};
const m = require('./mcp.js');
const call = (name, args) => m.handleRpc({ jsonrpc: '2.0', id: 7, method: 'tools/call', params: { name, arguments: args } }, ops);
"""


def test_protocol_and_tools():
    got = run_ts(["lib/mcp.ts"], FAKE_OPS + """
(async () => {
  const init = await m.handleRpc({ jsonrpc: '2.0', id: 1, method: 'initialize', params: { protocolVersion: '2025-03-26' } }, ops);
  const initNew = await m.handleRpc({ jsonrpc: '2.0', id: 2, method: 'initialize', params: { protocolVersion: '2099-01-01' } }, ops);
  const note = await m.handleRpc({ jsonrpc: '2.0', method: 'notifications/initialized' }, ops);
  const list = await m.handleRpc({ jsonrpc: '2.0', id: 3, method: 'tools/list' }, ops);
  const nope = await m.handleRpc({ jsonrpc: '2.0', id: 4, method: 'resources/list' }, ops);
  const badTool = await call('drop_table', {});
  const ping = await m.handleRpc({ jsonrpc: '2.0', id: 5, method: 'ping' }, ops);
  out({ init, initNewVer: initNew.result.protocolVersion, note, names: list.result.tools.map((t) => t.name),
        readOnly: list.result.tools.filter((t) => t.annotations.readOnlyHint).map((t) => t.name),
        destructive: list.result.tools.filter((t) => t.annotations.destructiveHint).map((t) => t.name),
        nope: nope.error, badTool: badTool.error, ping });
})();
""", {})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    r = got["init"]["result"]
    assert got["init"]["id"] == 1 and r["protocolVersion"] == "2025-03-26" and r["capabilities"] == {"tools": {"listChanged": False}}
    assert r["serverInfo"]["name"] == "mirrorball-site" and "오늘 2026-12-13" in r["instructions"]
    assert got["initNewVer"] == "2025-06-18" and got["note"] is None
    assert got["names"] == ["get_site_schedule", "add_notice", "delete_notice", "add_vacation", "remove_vacation"]
    assert got["readOnly"] == ["get_site_schedule"] and got["destructive"] == ["delete_notice", "remove_vacation"]
    assert got["nope"]["code"] == -32601 and got["badTool"]["code"] == -32602
    assert got["ping"] == {"jsonrpc": "2.0", "id": 5, "result": {}}


def test_tools_do_only_notices_and_vacations_with_checks():
    got = run_ts(["lib/mcp.ts"], FAKE_OPS + """
(async () => {
  const r = {};
  r.sched = (await call('get_site_schedule', {})).result;
  r.add = (await call('add_notice', { title: ' 1월 예약 열었어요 ', show_until: '2027-01-10' })).result;
  r.addPast = (await call('add_notice', { title: '지난 공지', show_from: '2026-11-01', show_until: '2026-11-30' })).result;
  r.addLong = (await call('add_notice', { title: 'x'.repeat(41), show_until: '2027-01-10' })).result;
  r.del = (await call('delete_notice', { notice_id: '11111111-2222-4333-8444-555555555555' })).result;
  r.delBad = (await call('delete_notice', { notice_id: 'drop' })).result;
  r.vac = (await call('add_vacation', { from: '2027-02-06', to: '2027-02-09' })).result;
  r.vacOne = (await call('add_vacation', { from: '2027-03-01' })).result;
  r.vacBack = (await call('add_vacation', { from: '2027-02-09', to: '2027-02-06' })).result;
  r.vacLong = (await call('add_vacation', { from: '2027-02-01', to: '2027-06-01' })).result;
  r.rm = (await call('remove_vacation', { from: '2026-12-24' })).result;
  r.rmNone = (await call('remove_vacation', { from: '2026-12-25' })).result;
  out({ r, calls });
})();
""", {})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    r, calls = got["r"], got["calls"]
    sched = r["sched"]["content"][0]["text"]
    assert "손님 페이지: https://hayewoni.com/ (오늘 2026-12-13)" in sched
    assert "- [보이는 중] 연말 휴무 안내 (12.10 ~ 12.26) id=11111111-2222-4333-8444-555555555555" in sched
    assert "- [보이는 중] 12.24(목) ~ 12.26(토) from=2026-12-24" in sched
    assert r["add"].get("isError") is None and "1월 예약 열었어요" in r["add"]["content"][0]["text"]
    assert ["addNotice", {"title": "1월 예약 열었어요", "body": "", "show_from": "2026-12-13", "show_until": "2027-01-10"}] in calls
    for bad in ("addPast", "addLong", "delBad", "vacBack", "vacLong", "rmNone"):
        assert r[bad]["isError"] is True, bad
    assert r["del"].get("isError") is None and r["rm"].get("isError") is None
    assert ["addOff", "2027-03-01", "2027-03-01"] in calls and ["addOff", "2027-02-06", "2027-02-09"] in calls
    assert "1.23부터 보여요" in r["vac"]["content"][0]["text"]                                    # 14일 전부터
    assert sum(1 for c in calls if c[0] == "addNotice") == 1                                       # 걸러진 건 DB 에 안 간다


def test_keys_are_random_base64url_and_hashed():
    got = run_ts(["lib/connector-key.ts"], """
const k = require('./connector-key.js');
(async () => {
  const a = k.newConnectorKey(), b = k.newConnectorKey();
  out({ a, b, abc: await k.sha256hex('abc'), max: k.CONNECTORS_MAX });
})();
""", {})
    if got is None:
        pytest.skip("node · web/node_modules 가 없다")
    assert re.fullmatch(r"[A-Za-z0-9_-]{43}", got["a"]) and got["a"] != got["b"]
    assert got["abc"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert got["max"] == 5


def test_endpoint_checks_the_key_first_and_uses_no_login_cookie():
    order = [ROUTE.index(x) for x in ("if (!KEY.test(key))", ".eq('key_hash', await sha256hex(key))",
                                      "if (!k || k.revoked_at) return rpcError(401", "await request.json()",
                                      "siteOps(admin, k.tenant_id")]
    assert order == sorted(order)
    assert "supabaseServer" not in ROUTE and "cookies" not in ROUTE
    assert "status: 405, headers: { Allow: 'POST' }" in ROUTE and "status: 202" in ROUTE
    ops = (WEB / "lib" / "site-ops.ts").read_text(encoding="utf-8")
    assert ops.count(".eq('tenant_id', tenantId)") >= 3 and ops.count(".eq('id', tenantId)") == 2   # 그 매장 줄만
    mcp = (WEB / "lib" / "mcp.ts").read_text(encoding="utf-8")
    for leak in ("customers", "transactions", "pii", "content.save", "site-photos"):
        assert leak not in mcp and leak not in ops, leak                                           # 손님 정보 · 내용 · 사진 도구 없음


def test_app_makes_and_revokes_connections_after_the_site_check():
    api = (WEB / "app" / "api" / "site" / "route.ts").read_text(encoding="utf-8")
    gate = api.index(".from('site_pages').select('tenant_id').eq('tenant_id', tid).maybeSingle()")
    create = api[api.index("case 'connector.create'"):api.index("case 'connector.revoke'")]
    assert gate < api.index("case 'connector.create'")
    assert "key_hash: await sha256hex(key)" in create and "count ?? 0) >= CONNECTORS_MAX" in create
    assert "return NextResponse.json({ ok: true, id: (data[0] as { id: string }).id, key })" in create   # 열쇠는 이때 한 번만
    revoke = api[api.index("case 'connector.revoke'"):api.index("default:")]
    assert ".eq('id', id).eq('tenant_id', tid).is('revoked_at', null)" in revoke
    mgr = (WEB / "app" / "site" / "site-manager.tsx").read_text(encoding="utf-8")
    for part in ("AI 비서 연결", "action: 'connector.create'", "action: 'connector.revoke'", "/api/mcp/${j.key}",
                 "준비 중이에요 — 운영자가 SQL 0032", "공지 · 휴무뿐"):
        assert part in mgr, part
