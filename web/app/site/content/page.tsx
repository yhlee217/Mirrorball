export const runtime = 'edge';
export const dynamic = 'force-dynamic';

import { notFound } from 'next/navigation';
import { getTenantId, requireUser } from '@/lib/tenant';
import { cleanContent } from '@/lib/site-content';
import { BackButton } from '@/components/back-button';
import { ScreenReady } from '@/components/screen-timer';
import ContentEdit, { type View } from './content-edit';

/**
 * 손님 페이지 내용 고치기(개선 계획 v18 P1). 문은 /site 와 같다 — 앱 로그인 + 그 매장의 손님 페이지가 보이는 계정(RLS, 0030).
 * 손님 화면과 같은 모양으로 그린다(12.5 운영자 요청 '너무 생긴 게 달라서 불편') — 그래서 지금 페이지에 나간 content.json 을
 * 늘 읽는다: 고칠 수 없는 칸(이름 · 직함 · 매장 · 작업 칸, view)과, 고친 적 없을 때의 첫 내용.
 */
type PageRow = { tenant_id: string; site_url: string; content: unknown };

export default async function SiteContentPage({ searchParams }: { searchParams: Promise<{ t?: string }> }) {
  const { supabase } = await requireUser();
  const { data, error } = await supabase.from('site_pages').select('tenant_id,site_url,content');
  const pages = error ? [] : ((data as PageRow[] | null) ?? []);
  if (!pages.length) notFound();
  const want = (await searchParams).t;
  const own = await getTenantId(supabase);
  const page = pages.find((p) => p.tenant_id === want) ?? pages.find((p) => p.tenant_id === own) ?? pages[0];

  // fetch 옵션에 cache 를 넣지 않는다 — Cloudflare 실행 환경(wrangler.toml compatibility_date 2024-11-01)은 cache 칸을
  // 모르고 예외를 던진다(12.5 '내용 고치기가 안 된다'). 이 화면은 어차피 매번 새로 그린다(force-dynamic).
  let live: Record<string, unknown> | null = null;
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), 6000);
  try {
    const r = await fetch(page.site_url + 'content.json', { signal: ctl.signal });
    if (r.ok) live = (await r.json()) as Record<string, unknown>;
  } catch {
    // 못 읽으면 아래에서 알린다(고친 내용이 DB 에 있으면 그것으로 고칠 수 있다)
  } finally {
    clearTimeout(timer);
  }
  const raw: unknown = page.content ?? live;
  const c = raw ? cleanContent(raw) : null;
  const domain = page.site_url.replace(/^https:\/\//, '').replace(/\/$/, '');
  const v = (live?.view ?? null) as View | null;
  const view: View = v && typeof v.display_name === 'string'
    ? v
    : { display_name: domain, korean_name: '', role: '', salon: '', portfolio_labels: [] };
  const back = '/site' + (pages.length > 1 ? `?t=${page.tenant_id}` : '');

  return (
    <main className="wrap">
      <div className="bar">
        <BackButton fallback={back} />
        <div className="ttl" style={{ marginLeft: 10 }}>페이지 내용</div>
      </div>
      <div className="body">
        {c && c.ok ? (
          <ContentEdit
            tenantId={page.tenant_id}
            siteUrl={page.site_url}
            initial={c.value}
            view={view}
            deployReady={!!process.env.GITHUB_DEPLOY_TOKEN}
          />
        ) : (
          <div className="card">
            <div className="empty">
              <div className="empty-t">지금 내용을 불러오지 못했어요</div>
              <div className="empty-h">
                {c && !c.ok ? `저장된 내용에 문제가 있어요 — ${c.error}` : '손님 페이지에 잠시 닿지 못했어요. 조금 뒤 다시 열어 주세요.'}
              </div>
            </div>
          </div>
        )}
      </div>
      <ScreenReady />
    </main>
  );
}
