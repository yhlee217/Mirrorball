import { addDays, dayLabel, shortDate } from './week';

/**
 * 손님 페이지 관리(개선 계획 v18) — 공지 · 휴무 안내의 상태와 입력 검사. 화면(/site) · API(/api/site)가 같은 기준을 쓴다.
 *
 * 공지는 '보이는 기간'(첫날 ~ 끝날) 안에만 손님 페이지에 뜬다. 휴무는 설정의 휴가 기간을 그대로 쓰고, 쉬는 첫날
 * OFF_LEAD_DAYS 일 전부터 끝날까지 뜬다 — 손님 페이지의 공개 함수(0030 site_public)와 같은 날수다(테스트가 본다).
 */
export const OFF_LEAD_DAYS = 14;
export const TITLE_MAX = 40;
export const BODY_MAX = 300;
export const SPAN_MAX_DAYS = 366;

export type Notice = { id: string; title: string; body: string; show_from: string; show_until: string };
export type OffRange = { from: string; to: string };
export type SiteStatus = 'on' | 'next' | 'past';

export const STATUS_WORD: Record<SiteStatus, string> = { on: '보이는 중', next: '예정', past: '지난' };

/** 공지가 오늘 손님 페이지에 보이나. */
export function noticeStatus(n: { show_from: string; show_until: string }, today: string): SiteStatus {
  if (n.show_until < today) return 'past';
  return n.show_from > today ? 'next' : 'on';
}

/** 휴가가 손님 페이지에 보이기 시작하는 날 — 쉬는 첫날 14일 전. */
export const offVisibleFrom = (r: OffRange): string => addDays(r.from, -OFF_LEAD_DAYS);

/** 휴가가 오늘 손님 페이지에 보이나(휴무 알리기가 켜져 있을 때). */
export function offStatus(r: OffRange, today: string): SiteStatus {
  if (r.to < today) return 'past';
  return offVisibleFrom(r) > today ? 'next' : 'on';
}

/** '12.24(목) ~ 12.26(토)' — 하루면 '12.24(목)'. */
export function rangeLabel(from: string, to: string): string {
  return from === to ? dayLabel(from) : `${dayLabel(from)} ~ ${dayLabel(to)}`;
}

/** 'YYYY-MM-DD' 이고 달력에 있는 날인가. */
export function isDay(s: unknown): s is string {
  if (typeof s !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
  const t = Date.parse(s + 'T00:00:00Z');
  return !Number.isNaN(t) && new Date(t).toISOString().slice(0, 10) === s;
}

/** 공지 입력 검사 — 앞뒤 공백을 걷고, 기간이 거꾸로면 알린다(뒤집지 않는다 — 실수일 수 있다). */
export function cleanNotice(raw: unknown):
  | { ok: true; value: { title: string; body: string; show_from: string; show_until: string } }
  | { ok: false; error: string } {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const title = typeof r.title === 'string' ? r.title.trim() : '';
  const body = typeof r.body === 'string' ? r.body.trim() : '';
  if (!title) return { ok: false, error: '제목을 적어 주세요' };
  if (title.length > TITLE_MAX) return { ok: false, error: `제목은 ${TITLE_MAX}자까지예요` };
  if (body.length > BODY_MAX) return { ok: false, error: `내용은 ${BODY_MAX}자까지예요` };
  if (!isDay(r.show_from) || !isDay(r.show_until)) return { ok: false, error: '보이는 기간을 골라 주세요' };
  if (r.show_until < r.show_from) return { ok: false, error: '끝날이 첫날보다 앞이에요' };
  if (addDays(r.show_from, SPAN_MAX_DAYS) < r.show_until) return { ok: false, error: '보이는 기간은 1년까지예요' };
  return { ok: true, value: { title, body, show_from: r.show_from, show_until: r.show_until } };
}

export type TimelineItem = {
  kind: 'notice' | 'off';
  from: string;
  to: string;
  title: string;
  status: SiteStatus;
  /** 공지 id — 휴무는 첫날(설정의 휴가 기간은 첫날로 구분한다) */
  key: string;
  /** 휴무가 보이기 시작하는 날(예정일 때 화면에 적는다) */
  visibleFrom?: string;
};

/**
 * 손님 페이지 일정 — 공지와 휴무를 날짜순 한 줄씩. 지난 것은 따로(past) — 화면은 접어 둔다.
 * 휴무 알리기가 꺼져 있으면 휴무는 손님 페이지에 안 나가므로 상태를 'next'/'on' 대신 그대로 두고 화면이 흐리게 그린다.
 */
export function timeline(notices: Notice[], offs: OffRange[], today: string): { live: TimelineItem[]; past: TimelineItem[] } {
  const items: TimelineItem[] = [
    ...notices.map((n) => ({
      kind: 'notice' as const, from: n.show_from, to: n.show_until, title: n.title,
      status: noticeStatus(n, today), key: n.id,
    })),
    ...offs.map((r) => ({
      kind: 'off' as const, from: r.from, to: r.to, title: `휴가 ${spanDays(r)}일`,
      status: offStatus(r, today), key: r.from, visibleFrom: offVisibleFrom(r),
    })),
  ];
  // 보이는 중 → 예정, 같은 상태면 먼저 시작하는 것부터. 지난 것은 최근 것부터.
  const order = (a: TimelineItem, b: TimelineItem) =>
    (a.status === b.status ? 0 : a.status === 'on' ? -1 : 1) || (a.from < b.from ? -1 : a.from > b.from ? 1 : 0);
  return {
    live: items.filter((i) => i.status !== 'past').sort(order),
    past: items.filter((i) => i.status === 'past').sort((a, b) => (a.to < b.to ? 1 : a.to > b.to ? -1 : 0)),
  };
}

/** 휴가 일수(첫날 · 끝날 포함). */
export function spanDays(r: OffRange): number {
  return Math.round((Date.parse(r.to + 'T00:00:00Z') - Date.parse(r.from + 'T00:00:00Z')) / 86400000) + 1;
}

/** 일정 줄의 날짜 칸 — 보이는 중인 공지는 '지금 ~ 12.26', 그 밖엔 '12.24 ~ 12.26'. */
export function whenLabel(i: TimelineItem): string {
  const to = shortDate(i.to);
  if (i.kind === 'notice' && i.status === 'on') return `지금 ~ ${to}`;
  return i.from === i.to ? shortDate(i.from) : `${shortDate(i.from)} ~ ${to}`;
}

/** 인스타 DM AI 답변용 정보(12.12) — 손님 페이지의 llms.txt(마크다운)를 인스타에 붙여 넣기 좋은 글로 — 제목 표시(#) · 인용 표시(>)만 걷는다. */
export function dmPlain(md: string): string {
  return md
    .split('\n')
    .map((l) => l.replace(/^#{1,6}\s+/, '').replace(/^>\s?/, ''))
    .join('\n')
    .replace(/\n{3,}/g, '\n\n')
    .trim();
}
