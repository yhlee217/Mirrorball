export const runtime = 'edge';

import { NextResponse } from 'next/server';
import { createClient } from '@supabase/supabase-js';
import { handleRpc } from '@/lib/mcp';
import { siteOps } from '@/lib/site-ops';
import { kstNow } from '@/lib/kst';
import { sha256hex } from '@/lib/connector-key';

/**
 * AI 비서 연결(MCP, 12.12 '메타 뮤즈와 연동' 3번) — 비서(뮤즈 · Claude 등)가 https://(앱)/api/mcp/{열쇠} 로 부른다.
 *
 * 문: 주소의 열쇠(무작위 32바이트, base64url 43자)를 sha256 으로 바꿔 0032 site_connector_keys 에서 찾는다 — 없거나 끊긴(revoked)
 * 열쇠면 401. 찾으면 그 매장의 공지 · 휴가만 다룬다(lib/site-ops — 모든 쿼리에 tenant_id). 로그인 쿠키는 쓰지 않는다.
 * 전송은 MCP Streamable HTTP 의 단순한 꼴 — POST 한 번에 JSON 으로 답, 알림만 오면 202, 세션 · SSE 없음(GET 은 405).
 */
const KEY = /^[A-Za-z0-9_-]{43}$/;

const rpcError = (status: number, code: number, message: string) =>
  NextResponse.json({ jsonrpc: '2.0', id: null, error: { code, message } }, { status });

export async function GET() {
  return new NextResponse(null, { status: 405, headers: { Allow: 'POST' } });
}

export async function DELETE() {
  return new NextResponse(null, { status: 405, headers: { Allow: 'POST' } });
}

export async function POST(request: Request, { params }: { params: Promise<{ key: string }> }) {
  const { key } = await params;
  if (!KEY.test(key)) return rpcError(401, -32001, '연결 주소가 올바르지 않아요');
  const admin = createClient(process.env.NEXT_PUBLIC_SUPABASE_URL!, process.env.SUPABASE_SERVICE_ROLE_KEY!, {
    auth: { persistSession: false },
  });
  const { data: row } = await admin
    .from('site_connector_keys')
    .select('id,tenant_id,revoked_at,last_used_at')
    .eq('key_hash', await sha256hex(key))
    .maybeSingle();
  const k = row as { id: string; tenant_id: string; revoked_at: string | null; last_used_at: string | null } | null;
  if (!k || k.revoked_at) return rpcError(401, -32001, '끊겼거나 없는 연결이에요 — 앱 손님 페이지에서 새 연결 주소를 만드세요');
  const { data: page } = await admin.from('site_pages').select('site_url').eq('tenant_id', k.tenant_id).maybeSingle();
  if (!page) return rpcError(404, -32001, '손님 페이지가 없어요');

  let body: unknown;
  try {
    body = await request.json();
  } catch {
    return rpcError(400, -32700, 'Parse error');
  }
  const ops = siteOps(admin, k.tenant_id, (page as { site_url: string }).site_url, kstNow().date);
  const batch = Array.isArray(body);
  const replies = (await Promise.all((batch ? (body as unknown[]) : [body]).map((m) => handleRpc(m, ops)))).filter(Boolean);

  // 마지막 사용 — 화면의 '연결된 비서' 목록에 보인다(10분에 한 번만 적는다)
  if (!k.last_used_at || Date.now() - Date.parse(k.last_used_at) > 10 * 60000) {
    await admin.from('site_connector_keys').update({ last_used_at: new Date().toISOString() }).eq('id', k.id);
  }
  if (!replies.length) return new NextResponse(null, { status: 202 });
  return NextResponse.json(batch ? replies : replies[0]);
}
