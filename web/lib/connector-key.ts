/**
 * AI 비서 연결 열쇠(0032 site_connector_keys) — 무작위 32바이트를 base64url(43자)로, DB 엔 sha256(16진 64자)만.
 * 열쇠는 연결 주소(https://(앱)/api/mcp/{열쇠}) 안에 들어가 한 번만 보여 준다. 서버(엣지)에서만 쓴다.
 */
export async function sha256hex(s: string): Promise<string> {
  const d = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(s));
  return Array.from(new Uint8Array(d), (b) => b.toString(16).padStart(2, '0')).join('');
}

export function newConnectorKey(): string {
  const bytes = crypto.getRandomValues(new Uint8Array(32));
  let bin = '';
  for (const b of bytes) bin += String.fromCharCode(b);
  return btoa(bin).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
}

export const CONNECTORS_MAX = 5;
