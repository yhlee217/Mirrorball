import {
  BODY_MAX, STATUS_WORD, TITLE_MAX, cleanNotice, isDay, noticeStatus, offStatus, offVisibleFrom, rangeLabel,
  type Notice, type OffRange,
} from './site';

/**
 * AI 비서 연결(MCP — Model Context Protocol, 12.12 운영자 '메타 뮤즈와 연동' 3번).
 *
 * 뮤즈 · Claude 같은 비서가 https://(앱)/api/mcp/{열쇠} 로 부르면 손님 페이지의 공지 · 휴무를 말로 맡길 수 있다 — '다음 주 화요일
 * 휴무 넣어줘', '연말 공지 올려줘'. 열 수 있는 건 공개 페이지에 나가는 공지 · 휴무뿐이다(손님 정보 · 통계 · 내용 고치기 · 사진 없음).
 * 여기는 주고받는 말(JSON-RPC)과 도구만 — DB 는 SiteOps 로 받는다(lib/site-ops, 테스트는 가짜). 전송은 Streamable HTTP 의
 * 단순한 꼴(POST 한 번에 JSON 하나로 답, 알림엔 202, 세션 없음).
 */
export const PROTOCOL_VERSIONS = ['2025-06-18', '2025-03-26', '2024-11-05'] as const;
export const SERVER_INFO = { name: 'mirrorball-site', title: '미러볼 손님 페이지', version: '1.0.0' };

export type SiteOps = {
  siteUrl: string;
  today: string;
  schedule(): Promise<{ notices: Notice[]; off: OffRange[]; showOff: boolean }>;
  addNotice(v: { title: string; body: string; show_from: string; show_until: string }): Promise<string>;
  deleteNotice(id: string): Promise<boolean>;
  addOff(from: string, to: string): Promise<OffRange[]>;
  removeOff(from: string): Promise<boolean>;
};

export type RpcReply = {
  jsonrpc: '2.0';
  id: string | number | null;
  result?: unknown;
  error?: { code: number; message: string };
};

const DAY = { type: 'string', pattern: '^\\d{4}-\\d{2}-\\d{2}$' };
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export const TOOLS = [
  {
    name: 'get_site_schedule',
    title: '공지 · 휴무 보기',
    description: '손님 페이지에 지금 보이거나 앞으로 보일 공지와 휴무(휴가 기간)를 보여 준다. 공지를 지우거나 휴무를 뺄 때 쓸 id · 날짜도 여기서 본다.',
    inputSchema: { type: 'object', properties: {}, additionalProperties: false },
    annotations: { readOnlyHint: true, openWorldHint: false },
  },
  {
    name: 'add_notice',
    title: '공지 올리기',
    description: `손님 페이지 소개 아래 카드에 공지를 올린다. 보이는 기간(첫날 ~ 끝날) 안에만 보인다. 제목 ${TITLE_MAX}자 · 내용 ${BODY_MAX}자까지. 날짜는 YYYY-MM-DD(한국 날짜), 첫날을 비우면 오늘.`,
    inputSchema: {
      type: 'object',
      properties: {
        title: { type: 'string', maxLength: TITLE_MAX, description: '예: 연말 휴무 안내' },
        body: { type: 'string', maxLength: BODY_MAX, description: '선택 — 한두 문장' },
        show_from: { ...DAY, description: '보이기 시작하는 날(YYYY-MM-DD), 비우면 오늘' },
        show_until: { ...DAY, description: '보이는 마지막 날(YYYY-MM-DD)' },
      },
      required: ['title', 'show_until'],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: false },
  },
  {
    name: 'delete_notice',
    title: '공지 지우기',
    description: '공지를 지운다. notice_id 는 get_site_schedule 에서 본다.',
    inputSchema: {
      type: 'object',
      properties: { notice_id: { type: 'string', description: '공지 id(uuid)' } },
      required: ['notice_id'],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
  },
  {
    name: 'add_vacation',
    title: '휴무 넣기',
    description: '쉬는 기간을 넣는다(앱 설정의 휴무와 같은 목록 — 통계 · 챙길 고객에도 쓰인다). 손님 페이지엔 쉬는 첫날 14일 전부터 끝날까지 보인다. 하루면 to 를 비운다.',
    inputSchema: {
      type: 'object',
      properties: {
        from: { ...DAY, description: '쉬는 첫날(YYYY-MM-DD)' },
        to: { ...DAY, description: '쉬는 마지막 날(YYYY-MM-DD), 하루면 비움' },
      },
      required: ['from'],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: false, openWorldHint: false },
  },
  {
    name: 'remove_vacation',
    title: '휴무 빼기',
    description: '넣어 둔 휴가 기간을 뺀다. from 은 그 기간의 첫날(get_site_schedule 에서 본다).',
    inputSchema: {
      type: 'object',
      properties: { from: { ...DAY, description: '빼려는 휴가의 첫날(YYYY-MM-DD)' } },
      required: ['from'],
      additionalProperties: false,
    },
    annotations: { readOnlyHint: false, destructiveHint: true, openWorldHint: false },
  },
] as const;

const text = (t: string, extra?: Record<string, unknown>, isError = false) => ({
  content: [{ type: 'text', text: t }],
  ...(extra ? { structuredContent: extra } : {}),
  ...(isError ? { isError: true } : {}),
});
const short = (d: string) => `${Number(d.slice(5, 7))}.${Number(d.slice(8, 10))}`;

function scheduleText(siteUrl: string, today: string, notices: Notice[], off: OffRange[], showOff: boolean): string {
  const lines = [`손님 페이지: ${siteUrl} (오늘 ${today})`, '', '공지:'];
  const live = notices.filter((n) => noticeStatus(n, today) !== 'past');
  lines.push(...(live.length ? live.map((n) => `- [${STATUS_WORD[noticeStatus(n, today)]}] ${n.title} (${short(n.show_from)} ~ ${short(n.show_until)}) id=${n.id}`)
    : ['- 없음']));
  lines.push('', `휴무(휴가 기간)${showOff ? '' : ' — 손님 페이지에 알리기 꺼짐'}:`);
  const offs = off.filter((r) => offStatus(r, today) !== 'past');
  lines.push(...(offs.length ? offs.map((r) => {
    const st = offStatus(r, today);
    const when = st === 'next' ? ` · ${short(offVisibleFrom(r))}부터 손님 페이지에` : '';
    return `- [${STATUS_WORD[st]}${when}] ${rangeLabel(r.from, r.to)} from=${r.from}`;
  }) : ['- 없음']));
  return lines.join('\n');
}

async function callTool(name: string, args: Record<string, unknown>, ops: SiteOps) {
  switch (name) {
    case 'get_site_schedule': {
      const s = await ops.schedule();
      return text(scheduleText(ops.siteUrl, ops.today, s.notices, s.off, s.showOff), { today: ops.today, ...s });
    }
    case 'add_notice': {
      const c = cleanNotice({ ...args, show_from: args.show_from || ops.today });
      if ('error' in c) return text(c.error, undefined, true);   // 'in' 으로 — 엄격 모드가 아닌 컴파일(테스트)에서도 좁혀진다
      if (c.value.show_until < ops.today) return text('끝날이 오늘보다 앞이에요 — 손님에게 한 번도 안 보여요', undefined, true);
      const id = await ops.addNotice(c.value);
      const when = c.value.show_from <= ops.today ? '지금부터' : `${short(c.value.show_from)}부터`;
      return text(`공지를 올렸어요 — '${c.value.title}', ${when} ${short(c.value.show_until)}까지 ${ops.siteUrl} 소개 아래에 보여요. id=${id}`, { id, ...c.value });
    }
    case 'delete_notice': {
      const id = typeof args.notice_id === 'string' ? args.notice_id : '';
      if (!UUID.test(id)) return text('notice_id 가 올바르지 않아요 — get_site_schedule 의 id 를 쓰세요', undefined, true);
      return (await ops.deleteNotice(id)) ? text('공지를 지웠어요') : text('그 공지를 찾지 못했어요', undefined, true);
    }
    case 'add_vacation': {
      const from = args.from;
      const to = args.to || args.from;
      if (!isDay(from) || !isDay(to)) return text('날짜는 YYYY-MM-DD 로 주세요', undefined, true);
      if (to < from) return text('마지막 날이 첫날보다 앞이에요', undefined, true);
      if (Date.parse(to) - Date.parse(from) > 90 * 86400000) return text('휴가는 한 번에 90일까지예요', undefined, true);
      if (to < ops.today) return text('이미 지난 기간이에요', undefined, true);
      const list = await ops.addOff(from, to);
      return text(`휴무를 넣었어요 — ${rangeLabel(from, to)}. 손님 페이지엔 ${short(offVisibleFrom({ from, to }))}부터 보여요(휴무 알리기가 켜져 있을 때).`, { off: list });
    }
    case 'remove_vacation': {
      if (!isDay(args.from)) return text('from 은 YYYY-MM-DD 로 주세요', undefined, true);
      return (await ops.removeOff(args.from)) ? text(`휴무를 뺐어요 — ${args.from} 부터의 휴가`) : text('그날 시작하는 휴가가 없어요', undefined, true);
    }
    default:
      return null;
  }
}

/** JSON-RPC 한 통을 처리한다. 알림(id 없음)이면 null — 답하지 않는다. */
export async function handleRpc(raw: unknown, ops: SiteOps): Promise<RpcReply | null> {
  const msg = (raw && typeof raw === 'object' ? raw : {}) as { id?: unknown; method?: unknown; params?: unknown };
  const id = typeof msg.id === 'string' || typeof msg.id === 'number' ? msg.id : null;
  const isNote = !('id' in msg);
  const ok = (result: unknown): RpcReply => ({ jsonrpc: '2.0', id, result });
  const fail = (code: number, message: string): RpcReply => ({ jsonrpc: '2.0', id, error: { code, message } });
  if (typeof msg.method !== 'string') return isNote ? null : fail(-32600, 'Invalid Request');
  const params = (msg.params && typeof msg.params === 'object' ? msg.params : {}) as Record<string, unknown>;

  switch (msg.method) {
    case 'initialize': {
      const want = String(params.protocolVersion ?? '');
      return ok({
        protocolVersion: (PROTOCOL_VERSIONS as readonly string[]).includes(want) ? want : PROTOCOL_VERSIONS[0],
        capabilities: { tools: { listChanged: false } },
        serverInfo: SERVER_INFO,
        instructions: `${ops.siteUrl} 손님 페이지의 공지와 휴무를 맡는다. 날짜는 한국 날짜 YYYY-MM-DD(오늘 ${ops.today}). 지우거나 뺄 땐 먼저 get_site_schedule 로 id · 날짜를 확인한다.`,
      });
    }
    case 'ping':
      return ok({});
    case 'tools/list':
      return ok({ tools: TOOLS });
    case 'tools/call': {
      const name = typeof params.name === 'string' ? params.name : '';
      const args = (params.arguments && typeof params.arguments === 'object' ? params.arguments : {}) as Record<string, unknown>;
      try {
        const r = await callTool(name, args, ops);
        return r ? ok(r) : fail(-32602, `Unknown tool: ${name}`);
      } catch (e) {
        return ok(text(`처리하지 못했어요 — ${(e as Error).message || '알 수 없는 오류'}`, undefined, true));
      }
    }
    default:
      if (isNote) return null;   // notifications/initialized 등
      return fail(-32601, `Method not found: ${msg.method}`);
  }
}
