import type { SupabaseClient } from '@supabase/supabase-js';
import { cleanOffDates } from './settings';
import type { SiteOps } from './mcp';
import type { Notice } from './site';

/**
 * AI 비서 연결(MCP)이 쓰는 DB 일 — 한 매장(tenantId)의 공지 · 휴가만. 서버 키 클라이언트를 받는다: 비서는 로그인한 사람이
 * 아니라 연결 열쇠(0032)로 들어오므로, /api/mcp 가 열쇠로 매장을 정한 뒤 그 매장 줄만 건드린다(모든 쿼리에 tenant_id).
 * 휴가는 tenants.settings.off_dates 에 있고(설정 화면 · 통계 · 챙길 고객이 같은 값을 쓴다) 다른 설정은 그대로 둔다.
 */
export function siteOps(admin: SupabaseClient, tenantId: string, siteUrl: string, today: string): SiteOps {
  const readSettings = async () => {
    const { data, error } = await admin.from('tenants').select('settings').eq('id', tenantId).maybeSingle();
    if (error || !data) throw new Error('매장 설정을 읽지 못했어요');
    return ((data as { settings: Record<string, unknown> | null }).settings ?? {}) as Record<string, unknown>;
  };
  const writeOff = async (stored: Record<string, unknown>, next: { from: string; to: string }[]) => {
    const { error } = await admin.from('tenants').update({ settings: { ...stored, off_dates: next } }).eq('id', tenantId);
    if (error) throw new Error('휴무를 저장하지 못했어요');
  };
  return {
    siteUrl,
    today,
    async schedule() {
      const [{ data: notices }, stored, { data: page }] = await Promise.all([
        admin.from('site_notices').select('id,title,body,show_from,show_until').eq('tenant_id', tenantId)
          .gte('show_until', today).order('show_from', { ascending: true }),
        readSettings(),
        admin.from('site_pages').select('show_offdays').eq('tenant_id', tenantId).maybeSingle(),
      ]);
      return {
        notices: (notices as Notice[] | null) ?? [],
        off: cleanOffDates(stored.off_dates).filter((r) => r.to >= today),
        showOff: (page as { show_offdays: boolean } | null)?.show_offdays !== false,
      };
    },
    async addNotice(v) {
      const { data, error } = await admin.from('site_notices').insert({ ...v, tenant_id: tenantId }).select('id');
      if (error || !data?.length) throw new Error('공지를 저장하지 못했어요');
      return (data[0] as { id: string }).id;
    },
    async deleteNotice(id) {
      const { data, error } = await admin.from('site_notices').delete().eq('id', id).eq('tenant_id', tenantId).select('id');
      if (error) throw new Error('공지를 지우지 못했어요');
      return !!data?.length;
    },
    async addOff(from, to) {
      const stored = await readSettings();
      const next = cleanOffDates([...cleanOffDates(stored.off_dates), { from, to }]);
      await writeOff(stored, next);
      return next;
    },
    async removeOff(from) {
      const stored = await readSettings();
      const cur = cleanOffDates(stored.off_dates);
      const next = cur.filter((r) => r.from !== from);
      if (next.length === cur.length) return false;
      await writeOff(stored, next);
      return true;
    },
  };
}
