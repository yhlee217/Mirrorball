export const runtime = 'edge';

import { NextResponse } from 'next/server';
import { createClient } from '@supabase/supabase-js';
import { supabaseServer } from '@/lib/supabase/server';
import { cleanOffDates } from '@/lib/settings';
import { cleanNotice, isDay } from '@/lib/site';
import { PHOTO_BUCKET, cleanContent, photoPaths, type SiteContent } from '@/lib/site-content';
import { dispatchDeploy } from '@/lib/site-deploy';
import { CONNECTORS_MAX, newConnectorKey, sha256hex } from '@/lib/connector-key';

/**
 * 손님 페이지 관리(개선 계획 v18) — 공지 쓰기 · 고치기 · 지우기, 휴무 넣기 · 빼기, 휴무 알리기 스위치, 내용 고치기(P1 —
 * 저장하면 배포를 바로 한 번 돌린다, lib/site-deploy).
 *
 * 문: 로그인 + 그 매장의 손님 페이지(site_pages)가 보이는 계정만 — 매장 멤버(하예원님)이거나 운영자 계정(0027). 보이는지는
 * DB 권한(RLS, 0030)이 정한다. 공지 · 스위치는 로그인한 계정 그대로 쓰므로 DB 가 다시 막는다. 휴가 기간은 tenants.settings
 * 에 있고 tenants 는 멤버 쓰기가 잠겨 있어(0008), 위 확인을 통과한 뒤 그 매장의 휴가 기간(off_dates)만 서버 키로 고친다.
 */
type Body = {
  action?: string;
  tenant_id?: string;
  id?: string;
  title?: string;
  body?: string;
  show_from?: string;
  show_until?: string;
  from?: string;
  to?: string;
  show?: boolean;
  content?: unknown;
  label?: string;
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function POST(request: Request) {
  // 다른 사이트에서 몰래 보내는 요청(폼)은 JSON 머리를 못 단다 — 로그인 쿠키(SameSite=Lax)와 함께 두 겹.
  if (!(request.headers.get('content-type') || '').includes('application/json')) {
    return NextResponse.json({ error: 'json only' }, { status: 415 });
  }
  const auth = await supabaseServer();
  const { data: { user } } = await auth.auth.getUser();
  if (!user) return NextResponse.json({ error: 'unauthorized' }, { status: 401 });

  let b: Body;
  try {
    b = (await request.json()) as Body;
  } catch {
    return NextResponse.json({ error: 'bad json' }, { status: 400 });
  }
  const tid = typeof b.tenant_id === 'string' && UUID.test(b.tenant_id) ? b.tenant_id : null;
  if (!tid) return NextResponse.json({ error: 'tenant' }, { status: 400 });

  // 이 계정에게 이 매장의 손님 페이지가 보이나(매장 멤버 · 운영자 — RLS). 안 보이면 없는 것처럼.
  const { data: page } = await auth.from('site_pages').select('tenant_id').eq('tenant_id', tid).maybeSingle();
  if (!page) return NextResponse.json({ error: 'not found' }, { status: 404 });

  switch (b.action) {
    case 'notice.save': {
      const c = cleanNotice(b);
      if (!c.ok) return NextResponse.json({ error: c.error }, { status: 400 });
      const id = typeof b.id === 'string' && UUID.test(b.id) ? b.id : null;
      const q = id
        ? auth.from('site_notices').update(c.value).eq('id', id).eq('tenant_id', tid).select('id')
        : auth.from('site_notices').insert({ ...c.value, tenant_id: tid }).select('id');
      const { data, error } = await q;
      if (error) return NextResponse.json({ error: error.message }, { status: 500 });
      if (!data?.length) return NextResponse.json({ error: 'not found' }, { status: 404 });
      return NextResponse.json({ ok: true, id: data[0].id });
    }
    case 'notice.delete': {
      const id = typeof b.id === 'string' && UUID.test(b.id) ? b.id : null;
      if (!id) return NextResponse.json({ error: 'id' }, { status: 400 });
      const { error } = await auth.from('site_notices').delete().eq('id', id).eq('tenant_id', tid);
      if (error) return NextResponse.json({ error: error.message }, { status: 500 });
      return NextResponse.json({ ok: true });
    }
    case 'offdays.show': {
      if (typeof b.show !== 'boolean') return NextResponse.json({ error: 'show' }, { status: 400 });
      const { error } = await auth.from('site_pages').update({ show_offdays: b.show }).eq('tenant_id', tid);
      if (error) return NextResponse.json({ error: error.message }, { status: 500 });
      return NextResponse.json({ ok: true });
    }
    case 'off.add':
    case 'off.delete': {
      if (!isDay(b.from) || (b.action === 'off.add' && b.to !== undefined && b.to !== '' && !isDay(b.to))) {
        return NextResponse.json({ error: '날짜를 골라 주세요' }, { status: 400 });
      }
      const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
        auth: { persistSession: false },
      });
      const { data: cur, error: readErr } = await admin.from('tenants').select('settings').eq('id', tid).maybeSingle();
      if (readErr || !cur) return NextResponse.json({ error: 'tenant' }, { status: 500 });
      const stored = ((cur as { settings: unknown }).settings ?? {}) as Record<string, unknown>;
      const now = cleanOffDates(stored.off_dates);
      const next = b.action === 'off.add'
        ? cleanOffDates([...now, { from: b.from, to: b.to || b.from }])
        : now.filter((r) => r.from !== b.from);
      // 설정의 다른 값은 그대로 — 휴가 기간만 바꾼다(설정 화면 · 통계 · 챙길 고객이 같은 값을 쓴다).
      const { error } = await admin.from('tenants').update({ settings: { ...stored, off_dates: next } }).eq('id', tid);
      if (error) return NextResponse.json({ error: error.message }, { status: 500 });
      return NextResponse.json({ ok: true, off_dates: next });
    }
    case 'content.save': {
      const c = cleanContent(b.content);
      if (!c.ok) return NextResponse.json({ error: c.error }, { status: 400 });
      const raw = (b.content && typeof b.content === 'object' ? b.content : {}) as Record<string, unknown>;
      const { data: before } = await auth.from('site_pages').select('content').eq('tenant_id', tid).maybeSingle();
      const old = ((before as { content: SiteContent | null } | null)?.content ?? null);
      // 사진 칸을 모르는 예전 화면이 저장해도 사진이 지워지지 않게 — 보내지 않은 칸은 그대로 둔다.
      const next: SiteContent = { ...c.value };
      if (!('photo' in raw) && old?.photo) next.photo = old.photo;
      if (!('photos' in raw) && old?.photos?.length) next.photos = old.photos;
      // 사진은 그 매장 자리(slug/)에 올린 것만 — 다른 매장 사진을 가리키지 못하게.
      const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
        auth: { persistSession: false },
      });
      const now = photoPaths(next);
      if (now.length) {
        const { data: t } = await admin.from('tenants').select('slug').eq('id', tid).maybeSingle();
        const slug = (t as { slug: string } | null)?.slug ?? '';
        if (!slug || now.some((p) => !p.startsWith(`${slug}/`))) {
          return NextResponse.json({ error: '사진을 다시 올려 주세요' }, { status: 400 });
        }
      }
      const { error } = await auth.from('site_pages').update({ content: next }).eq('tenant_id', tid);
      if (error) return NextResponse.json({ error: error.message }, { status: 500 });
      // 안 쓰게 된 사진은 저장소에서 지운다(손님 페이지는 배포 때 받아 둔 사본을 쓴다). 실패해도 저장은 된 것.
      const gone = photoPaths(old).filter((p) => !now.includes(p));
      if (gone.length) await admin.storage.from(PHOTO_BUCKET).remove(gone).catch(() => null);
      // 배포를 바로 한 번 — 토큰이 없거나 실패하면 저장만(10분마다 도는 site-content-check 가 알아서 배포). 돌렸으면 그 시각을 남긴다.
      const published = await dispatchDeploy();
      if (published) {
        await auth.from('site_pages').update({ publish_requested_at: new Date().toISOString() }).eq('tenant_id', tid);
      }
      return NextResponse.json({ ok: true, published });
    }
    case 'connector.create': {
      // AI 비서 연결(0032) — 열쇠는 여기서 한 번만 돌려주고 DB 엔 해시만. 이 매장 손님 페이지가 보이는 계정만(위에서 확인).
      const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
        auth: { persistSession: false },
      });
      const { count, error: cErr } = await admin.from('site_connector_keys').select('id', { count: 'exact', head: true })
        .eq('tenant_id', tid).is('revoked_at', null);
      if (cErr) return NextResponse.json({ error: '아직 준비 중이에요(SQL 0032)' }, { status: 500 });
      if ((count ?? 0) >= CONNECTORS_MAX) {
        return NextResponse.json({ error: `연결은 ${CONNECTORS_MAX}개까지예요 — 안 쓰는 연결을 끊어 주세요` }, { status: 400 });
      }
      const key = newConnectorKey();
      const label = typeof b.label === 'string' ? b.label.trim().slice(0, 40) : '';
      const { data, error } = await admin.from('site_connector_keys')
        .insert({ tenant_id: tid, key_hash: await sha256hex(key), label, created_by: user.id }).select('id');
      if (error || !data?.length) return NextResponse.json({ error: '연결 주소를 만들지 못했어요' }, { status: 500 });
      return NextResponse.json({ ok: true, id: (data[0] as { id: string }).id, key });
    }
    case 'connector.revoke': {
      const id = typeof b.id === 'string' && UUID.test(b.id) ? b.id : null;
      if (!id) return NextResponse.json({ error: 'id' }, { status: 400 });
      const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
        auth: { persistSession: false },
      });
      const { error } = await admin.from('site_connector_keys').update({ revoked_at: new Date().toISOString() })
        .eq('id', id).eq('tenant_id', tid).is('revoked_at', null);
      if (error) return NextResponse.json({ error: '끊지 못했어요' }, { status: 500 });
      return NextResponse.json({ ok: true });
    }
    default:
      return NextResponse.json({ error: 'action' }, { status: 400 });
  }
}
