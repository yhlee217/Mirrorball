export const runtime = 'edge';
export const dynamic = 'force-dynamic';

import { notFound } from 'next/navigation';
import { getTenantId, requireUser } from '@/lib/tenant';
import { cleanContent } from '@/lib/site-content';
import { BackButton } from '@/components/back-button';
import { ScreenReady } from '@/components/screen-timer';
import ContentEdit from './content-edit';

/**
 * 손님 페이지 내용 고치기(개선 계획 v18 P1). 문은 /site 와 같다 — 앱 로그인 + 그 매장의 손님 페이지가 보이는 계정(RLS, 0030).
 * 처음 고칠 때는 지금 손님 페이지에 나가 있는 내용(배포가 함께 올리는 content.json)에서 시작한다 — 저장소 YAML 과 같다.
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

  let raw: unknown = page.content;
  if (!raw) {
    // fetch 옵션에 cache 를 넣지 않는다 — Cloudflare 실행 환경(wrangler.toml compatibility_date 2024-11-01)은 cache 칸을
    // 모르고 예외를 던진다(12.5 '내용 고치기가 안 된다'). 이 화면은 어차피 매번 새로 그린다(force-dynamic).
    const ctl = new AbortController();
    const timer = setTimeout(() => ctl.abort(), 6000);
    try {
      const r = await fetch(page.site_url + 'content.json', { signal: ctl.signal });
      if (r.ok) raw = await r.json();
    } catch {
      // 못 읽으면 아래에서 알린다
    } finally {
      clearTimeout(timer);
    }
  }
  const c = raw ? cleanContent(raw) : null;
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
