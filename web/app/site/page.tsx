export const runtime = 'edge';
export const dynamic = 'force-dynamic';

import { notFound } from 'next/navigation';
import { createClient } from '@supabase/supabase-js';
import { getTenantId, requireUser } from '@/lib/tenant';
import { cleanOffDates } from '@/lib/settings';
import { kstNow } from '@/lib/kst';
import type { Notice } from '@/lib/site';
import { BackButton } from '@/components/back-button';
import { ScreenReady } from '@/components/screen-timer';
import SiteManager, { type Connector } from './site-manager';

/**
 * 손님 페이지 관리(개선 계획 v18 — 관리 화면 C안 '미리보기 중심', 12.5 운영자 선택).
 *
 * 문: 앱 로그인(이메일 코드) + 그 매장의 손님 페이지(site_pages)가 보이는 계정 — 매장 멤버(하예원님) · 운영자 계정(0027).
 * 보이는지는 DB 권한(RLS, 0030)이 정한다. 아무 손님 페이지도 안 보이면 없는 화면처럼(404) — 0030 전에도 그렇다.
 * 운영자는 매장 멤버가 아니라 tenants 를 못 읽으므로, 손님 페이지가 보이는 매장의 이름 · 휴가 기간만 서버 키로 읽는다.
 */
type PageRow = {
  tenant_id: string;
  site_url: string;
  show_offdays: boolean;
  content: { en_check?: string[] } | null;
  content_updated_at: string | null;
  publish_requested_at: string | null;
};
type TenantRow = { id: string; slug: string; salon_name: string; designer_name: string | null; settings: Record<string, unknown> | null };

export default async function SitePage({ searchParams }: { searchParams: Promise<{ t?: string }> }) {
  const { supabase } = await requireUser();
  const { data, error } = await supabase
    .from('site_pages')
    .select('tenant_id,site_url,show_offdays,content,content_updated_at,publish_requested_at');
  const pages = error ? [] : ((data as PageRow[] | null) ?? []);
  if (!pages.length) notFound();

  // 어느 매장 — 고른 매장(?t=, 운영자) → 내 매장 → 첫 줄.
  const want = (await searchParams).t;
  const own = await getTenantId(supabase);
  const page = pages.find((p) => p.tenant_id === want) ?? pages.find((p) => p.tenant_id === own) ?? pages[0];

  const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
    auth: { persistSession: false },
  });
  const [{ data: notices }, { data: tenants }, conn] = await Promise.all([
    supabase
      .from('site_notices')
      .select('id,title,body,show_from,show_until')
      .eq('tenant_id', page.tenant_id)
      .order('show_from', { ascending: true }),
    admin
      .from('tenants')
      .select('id,slug,salon_name,designer_name,settings')
      .in('id', pages.map((p) => p.tenant_id)),
    // AI 비서 연결(0032) — 이 계정에게 보이는 연결만(RLS). 표가 없으면(0032 전) null — 화면이 '준비 중'.
    supabase
      .from('site_connector_keys')
      .select('id,label,created_at,last_used_at')
      .eq('tenant_id', page.tenant_id)
      .is('revoked_at', null)
      .order('created_at', { ascending: true }),
  ]);
  const ts = (tenants as TenantRow[] | null) ?? [];
  const t = ts.find((x) => x.id === page.tenant_id);

  // 인스타 DM AI 답변용 정보 — 손님 페이지에 나간 요약(llms.txt, 배포가 만든다)을 그대로. fetch 에 cache 옵션을 넣지 않는다
  // (Cloudflare 실행 환경이 모른다 — 12.5). 못 읽으면 카드가 안내만 한다.
  let dmText: string | null = null;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 5000);
  try {
    const r = await fetch(page.site_url + 'llms.txt', { signal: ctl.signal });
    if (r.ok) dmText = (await r.text()).slice(0, 12000);
  } catch {
    dmText = null;
  } finally {
    clearTimeout(timer);
  }

  return (
    <main className="wrap">
      <div className="bar">
        <BackButton fallback="/settings" />
        <div className="ttl" style={{ marginLeft: 10 }}>손님 페이지</div>
      </div>
      <div className="body">
        <SiteManager
          tenantId={page.tenant_id}
          siteUrl={page.site_url}
          name={t?.designer_name || t?.salon_name || ''}
          salon={t?.salon_name ?? ''}
          showOff={page.show_offdays}
          notices={(notices as Notice[] | null) ?? []}
          off={cleanOffDates(t?.settings?.off_dates)}
          today={kstNow().date}
          content={{
            updatedAt: page.content_updated_at,
            publishAt: page.publish_requested_at,
            enCheck: Array.isArray(page.content?.en_check) ? page.content.en_check.length : 0,
            deployReady: !!process.env.GITHUB_DEPLOY_TOKEN,
          }}
          dmText={dmText}
          connectors={conn.error ? null : ((conn.data as Connector[] | null) ?? [])}
          sites={pages.length > 1 ? pages.map((p) => ({
            tenant_id: p.tenant_id,
            label: ts.find((x) => x.id === p.tenant_id)?.salon_name ?? p.site_url,
          })) : []}
        />
      </div>
      <ScreenReady />
    </main>
  );
}
