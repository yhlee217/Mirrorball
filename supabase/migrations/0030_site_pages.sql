-- 0030: 손님 페이지 관리 — 공지 · 휴무 안내 · 내용 고치기(개선 계획 v18).
--
-- 왜 필요한가
--   hayewoni.com(GitHub Pages — 저장소 designers/hayewoni.yaml 로 빌드)은 문구 하나도 운영자가 말하고 제가 파일을 고쳐야
--   바뀌었다. 휴가 기간은 앱 설정(tenants.settings.off_dates)에 이미 있는데 손님은 모른다. 하예원님과 운영자가 앱의
--   '손님 페이지' 화면(/site)에서 공지를 쓰고, 휴가 기간은 손님 페이지에 저절로 뜨게 한다.
--
-- 담는 것 — 손님 정보는 없다(공개 페이지에 그대로 나가는 글 · 날짜뿐)
--   site_pages    매장별 손님 페이지 하나 — 주소 · 휴무 알리기 스위치 · 고친 내용(P1) · 배포 요청 시각(P1)
--   site_notices  공지 — 제목(40자) · 내용(300자) · 보이는 기간(첫날 ~ 끝날, 매장 시간대 날짜)
--   site_public(slug)   손님 페이지가 열릴 때 부른다(공개 키) — 오늘 보일 공지, 앞으로 14일 안에 시작하거나 진행 중인 휴가
--                       날짜만. 다른 설정(VIP 기준 등) · 매장 열쇠 · 손님 정보는 돌려주지 않는다
--   site_content(slug)  배포가 부른다(공개 키, P1) — 고친 내용(공개 페이지에 그대로 나가는 글)
--
-- 문(권한)
--   매장 멤버(하예원님)는 자기 매장, 운영자 계정(0027 ops_readers)은 모든 매장을 읽고 쓴다. 공개 키(anon)는 표에 못 닿고
--   위 두 함수로만 읽는다. 손님 페이지를 새로 여는 것(행 추가 · 주소 바꾸기)은 SQL Editor 에서만 — 아래 hayewoni 한 줄.
--   휴가 기간 자체는 tenants.settings 에 그대로 있다(앱 서버가 권한을 확인한 뒤 고친다 — 0008 tenants 쓰기 잠금).
--
-- 실행 순서 — 0027 다음(운영자 계정 ops_is_reader 를 쓴다). 다시 돌려도 안전하다(if not exists · or replace · on conflict).

do $$
begin
  if to_regprocedure('public.ops_is_reader()') is null then
    raise exception '0030: 0027_ops_lock.sql 을 먼저 실행하세요(운영자 계정)';
  end if;
end $$;

create table if not exists public.site_pages (
  tenant_id            uuid primary key references public.tenants(id) on delete cascade,
  site_url             text not null check (site_url ~ '^https://[a-z0-9.-]+/$'),
  show_offdays         boolean not null default true,
  content              jsonb,                       -- P1: 고친 내용(ko · en). 비어 있으면 저장소 YAML 그대로
  content_updated_at   timestamptz,
  content_updated_by   uuid references auth.users(id) on delete set null,
  publish_requested_at timestamptz,                 -- P1: 앱이 배포를 마지막으로 돌린 시각
  updated_at           timestamptz not null default now()
);

create table if not exists public.site_notices (
  id          uuid primary key default gen_random_uuid(),
  tenant_id   uuid not null references public.site_pages(tenant_id) on delete cascade,
  title       text not null check (char_length(btrim(title)) between 1 and 40),
  body        text not null default '' check (char_length(body) <= 300),
  show_from   date not null,
  show_until  date not null,
  created_by  uuid references auth.users(id) on delete set null,
  created_at  timestamptz not null default now(),
  updated_at  timestamptz not null default now(),
  constraint site_notices_period check (show_until >= show_from and show_until - show_from <= 366)
);
create index if not exists site_notices_tenant_until on public.site_notices (tenant_id, show_until);

-- 고친 시각 · 고친 사람은 DB 가 적는다(앱이 보낸 값을 믿지 않는다).
create or replace function public.site_touch()
returns trigger
language plpgsql
set search_path = public
as $$
begin
  new.updated_at := now();
  if tg_table_name = 'site_pages' then
    if new.content is distinct from old.content then
      new.content_updated_at := now();
      new.content_updated_by := auth.uid();
    end if;
  elsif tg_op = 'INSERT' then
    new.created_by := auth.uid();
  end if;
  return new;
end
$$;

drop trigger if exists site_pages_touch on public.site_pages;
create trigger site_pages_touch before update on public.site_pages
  for each row execute function public.site_touch();
drop trigger if exists site_notices_touch on public.site_notices;
create trigger site_notices_touch before insert or update on public.site_notices
  for each row execute function public.site_touch();

alter table public.site_pages enable row level security;
alter table public.site_notices enable row level security;

drop policy if exists site_pages_read on public.site_pages;
create policy site_pages_read on public.site_pages for select
  using (tenant_id in (select current_tenant_ids()) or public.ops_is_reader());
drop policy if exists site_pages_write on public.site_pages;
create policy site_pages_write on public.site_pages for update
  using (tenant_id in (select current_tenant_ids()) or public.ops_is_reader())
  with check (tenant_id in (select current_tenant_ids()) or public.ops_is_reader());

drop policy if exists site_notices_rw on public.site_notices;
create policy site_notices_rw on public.site_notices for all
  using (tenant_id in (select current_tenant_ids()) or public.ops_is_reader())
  with check (tenant_id in (select current_tenant_ids()) or public.ops_is_reader());

-- 칸 단위로 연다 — 앱은 주소(site_url) · 고친 사람 · 시각을 못 바꾼다. 공개 키는 표에 못 닿는다.
revoke all on public.site_pages, public.site_notices from anon, authenticated;
grant select on public.site_pages to authenticated;
grant update (show_offdays, content, publish_requested_at) on public.site_pages to authenticated;
grant select, delete on public.site_notices to authenticated;
grant insert (tenant_id, title, body, show_from, show_until) on public.site_notices to authenticated;
grant update (title, body, show_from, show_until) on public.site_notices to authenticated;

-- 손님 페이지가 열릴 때(공개 키) — 오늘 보일 공지와, 쉬는 첫날 14일 전부터 끝날까지의 휴가 날짜만.
-- 14 는 앱(web/lib/site.ts OFF_LEAD_DAYS)과 같다(테스트가 본다).
create or replace function public.site_public(p_slug text)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  with s as (
    select t.id, t.settings, p.show_offdays,
           (now() at time zone coalesce(t.timezone, 'Asia/Seoul'))::date as today
    from public.tenants t
    join public.site_pages p on p.tenant_id = t.id
    where t.slug = p_slug
  )
  select jsonb_build_object(
    'today', s.today,
    'notices', coalesce((
      select jsonb_agg(jsonb_build_object('title', n.title, 'body', n.body, 'from', n.show_from, 'until', n.show_until)
                       order by n.show_from, n.created_at)
      from public.site_notices n
      where n.tenant_id = s.id and n.show_from <= s.today and n.show_until >= s.today
    ), '[]'::jsonb),
    'off', case when s.show_offdays then coalesce((
      select jsonb_agg(jsonb_build_object('from', r->>'from', 'to', r->>'to') order by r->>'from')
      from jsonb_array_elements(
        case when jsonb_typeof(s.settings->'off_dates') = 'array' then s.settings->'off_dates' else '[]'::jsonb end
      ) r
      where (r->>'from') ~ '^\d{4}-\d{2}-\d{2}$' and (r->>'to') ~ '^\d{4}-\d{2}-\d{2}$'
        and (r->>'to')::date >= s.today and (r->>'from')::date - 14 <= s.today
    ), '[]'::jsonb) else '[]'::jsonb end
  )
  from s
$$;
revoke all on function public.site_public(text) from public;
grant execute on function public.site_public(text) to anon, authenticated;

-- 배포가 부른다(공개 키, P1) — 고친 내용. 공개 페이지에 그대로 나가는 글이라 손님 정보가 없다.
create or replace function public.site_content(p_slug text)
returns jsonb
language sql
stable
security definer
set search_path = public
as $$
  select jsonb_build_object('content', p.content, 'updated_at', p.content_updated_at)
  from public.tenants t
  join public.site_pages p on p.tenant_id = t.id
  where t.slug = p_slug
$$;
revoke all on function public.site_content(text) from public;
grant execute on function public.site_content(text) to anon, authenticated;

-- 하예원님 손님 페이지(2026-12-05 hayewoni.com). 다른 매장은 사이트가 생길 때 이 줄을 하나 더.
insert into public.site_pages (tenant_id, site_url)
select id, 'https://hayewoni.com/' from public.tenants where slug = 'hayewoni'
on conflict (tenant_id) do nothing;
