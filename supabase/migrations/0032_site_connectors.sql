-- 0032: AI 비서 연결(MCP) — 손님 페이지 공지 · 휴무를 AI 비서(뮤즈 · Claude 등)에게 말로 맡긴다(12.12 운영자 '메타 뮤즈와 연동' 3번).
--
-- 무엇
--   site_connector_keys  연결 주소 열쇠 — 앱 '손님 페이지'에서 '연결 주소 만들기'를 누르면 앱 서버가 무작위 열쇠를 만들어 한 번만
--                        보여 주고, 여기엔 sha256 해시만 남긴다. 비서는 https://(앱)/api/mcp/{열쇠} 로 부른다.
--   비서가 할 수 있는 것: 공지 · 휴무 보기 · 공지 쓰기/지우기 · 휴가 넣기/빼기(공개 페이지에 나가는 것뿐). 손님 정보 · 통계 ·
--   내용 고치기 · 사진엔 닿지 않는다(/api/mcp 에 그런 도구가 없다).
--
-- 문(권한)
--   보기: 그 매장 멤버 · 운영자 계정(0027) — 화면의 '연결된 비서' 목록. 해시 칸은 아무에게도 열지 않는다(칸 단위 권한).
--   만들기 · 끊기 · '마지막 사용' 기록: 앱 서버만(서버 키) — 로그인 + 그 매장 손님 페이지 권한(0030 RLS) 확인 뒤 /api/site,
--   열쇠 확인 뒤 /api/mcp.
--
-- 실행 순서 — 0030 다음(site_pages 를 쓴다). 다시 돌려도 안전하다(if not exists · drop … if exists).

do $$
begin
  if to_regclass('public.site_pages') is null then
    raise exception '0032: 0030_site_pages.sql 을 먼저 실행하세요(손님 페이지)';
  end if;
end $$;

create table if not exists public.site_connector_keys (
  id           uuid primary key default gen_random_uuid(),
  tenant_id    uuid not null references public.site_pages(tenant_id) on delete cascade,
  key_hash     text not null unique check (key_hash ~ '^[0-9a-f]{64}$'),
  label        text not null default '' check (char_length(label) <= 40),
  created_by   uuid references auth.users(id) on delete set null,
  created_at   timestamptz not null default now(),
  last_used_at timestamptz,
  revoked_at   timestamptz
);
create index if not exists site_connector_keys_tenant on public.site_connector_keys (tenant_id) where revoked_at is null;

alter table public.site_connector_keys enable row level security;
drop policy if exists site_connector_keys_read on public.site_connector_keys;
create policy site_connector_keys_read on public.site_connector_keys for select
  using (tenant_id in (select current_tenant_ids()) or public.ops_is_reader());

revoke all on public.site_connector_keys from anon, authenticated;
grant select (id, tenant_id, label, created_at, last_used_at, revoked_at) on public.site_connector_keys to authenticated;
