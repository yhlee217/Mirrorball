export const runtime = 'edge';

import { NextResponse } from 'next/server';
import { createClient } from '@supabase/supabase-js';
import { supabaseServer } from '@/lib/supabase/server';
import { PHOTO_BUCKET } from '@/lib/site-content';

/**
 * 손님 페이지 사진 올리기(개선 계획 v18 — 프로필 · 작업 사진, 0031 site-photos 버킷).
 *
 * 문: 같은 사이트에서 보낸 요청(출처) + 로그인 + 그 매장의 손님 페이지가 보이는 계정(매장 멤버 · 운영자 — 0030 RLS). 그 뒤에만
 * 서버 키로 {매장 slug}/{무작위 이름} 에 올린다 — 버킷엔 공개 키 · 로그인 계정 쓰기 정책이 없다. 사진은 폰에서 긴 쪽 1600px
 * JPEG 로 줄여 오고(사진 속 위치 정보도 지워진다), 여기선 종류(첫 바이트까지) · 크기만 다시 본다.
 */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const EXT: Record<string, string> = { 'image/jpeg': 'jpg', 'image/webp': 'webp', 'image/png': 'png' };
const MAX_BYTES = 3 * 1024 * 1024;

/** 파일 첫 바이트가 말하는 종류 — 이름 · 머리에 적힌 종류는 믿지 않는다. */
function sniff(b: Uint8Array): string | null {
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return 'image/jpeg';
  if (b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return 'image/png';
  const ascii = (i: number, n: number) => String.fromCharCode(...b.slice(i, i + n));
  if (ascii(0, 4) === 'RIFF' && ascii(8, 4) === 'WEBP') return 'image/webp';
  return null;
}

/**
 * 같은 사이트에서 보낸 요청인가 — 브라우저가 붙인 Origin 의 호스트와 이 요청의 Host 를 견준다(Next.js 서버 액션과 같은 방식).
 * request.url 은 실행 환경이 다시 적은 주소라(로컬 Cloudflare 실행 환경에선 localhost) 견주는 데 쓰지 않는다 — 12.5 403.
 */
function sameSite(request: Request): boolean {
  const origin = request.headers.get('origin');
  const host = request.headers.get('x-forwarded-host') || request.headers.get('host');
  if (!origin || !host) return false;
  try {
    return new URL(origin).host === host.split(',')[0].trim();
  } catch {
    return false;
  }
}

export async function POST(request: Request) {
  // 폼 업로드는 JSON 머리를 못 다는 대신 출처로 막는다(로그인 쿠키 SameSite=Lax 와 두 겹).
  if (!sameSite(request)) return NextResponse.json({ error: 'origin' }, { status: 403 });
  const auth = await supabaseServer();
  const { data: { user } } = await auth.auth.getUser();
  if (!user) return NextResponse.json({ error: 'unauthorized' }, { status: 401 });

  let form: FormData;
  try {
    form = await request.formData();
  } catch {
    return NextResponse.json({ error: 'form' }, { status: 400 });
  }
  const tid = String(form.get('tenant_id') ?? '');
  if (!UUID.test(tid)) return NextResponse.json({ error: 'tenant' }, { status: 400 });
  const file = form.get('file');
  if (!(file instanceof Blob)) return NextResponse.json({ error: '사진을 골라 주세요' }, { status: 400 });
  if (file.size > MAX_BYTES) return NextResponse.json({ error: '사진이 너무 커요(3MB까지)' }, { status: 413 });
  const kind = sniff(new Uint8Array(await file.slice(0, 12).arrayBuffer()));
  if (!kind) return NextResponse.json({ error: '사진(JPEG · WebP · PNG)만 올릴 수 있어요' }, { status: 415 });

  // 이 계정에게 이 매장의 손님 페이지가 보이나(RLS). 안 보이면 없는 것처럼.
  const { data: page } = await auth.from('site_pages').select('tenant_id').eq('tenant_id', tid).maybeSingle();
  if (!page) return NextResponse.json({ error: 'not found' }, { status: 404 });

  const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
    auth: { persistSession: false },
  });
  const { data: t } = await admin.from('tenants').select('slug').eq('id', tid).maybeSingle();
  const slug = (t as { slug: string } | null)?.slug ?? '';
  if (!/^[a-z0-9_-]{1,40}$/.test(slug)) return NextResponse.json({ error: 'tenant' }, { status: 500 });

  const path = `${slug}/${crypto.randomUUID()}.${EXT[kind]}`;
  const { error } = await admin.storage.from(PHOTO_BUCKET).upload(path, file, {
    contentType: kind,
    upsert: false,
    cacheControl: '31536000',
  });
  if (error) {
    const missing = /bucket/i.test(error.message) && /not found/i.test(error.message);
    return NextResponse.json({ error: missing ? '사진 저장소가 아직 없어요(SQL 0031)' : error.message }, { status: 500 });
  }
  return NextResponse.json({ ok: true, path });
}
