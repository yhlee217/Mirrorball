'use client';

import { useMemo, useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { kstStamp } from '@/lib/kst';
import { shortDate } from '@/lib/week';
import { addDays } from '@/lib/week';
import {
  BODY_MAX, OFF_LEAD_DAYS, STATUS_WORD, TITLE_MAX, cleanNotice, dmPlain, noticeStatus, offStatus, rangeLabel, timeline, whenLabel,
  type Notice, type OffRange, type TimelineItem,
} from '@/lib/site';

/**
 * 손님 페이지 관리 화면 — C안 '미리보기 중심'(12.5 운영자 선택).
 * 맨 위에 지금 손님 페이지 첫 화면(작게) → 큰 버튼(공지 쓰기 · 휴무 넣기) → 공지 · 휴무를 날짜순 한 줄씩.
 * 미리보기의 공지 카드는 손님 페이지 B안(소개 아래 카드)과 같은 모양이다.
 */
type Props = {
  tenantId: string;
  siteUrl: string;
  name: string;
  salon: string;
  showOff: boolean;
  notices: Notice[];
  off: OffRange[];
  today: string;
  sites: { tenant_id: string; label: string }[];
  /** 페이지 내용(P1) — 마지막 저장 · 배포 요청 시각, 영어도 확인할 칸 수, 배포 토큰이 있나 */
  content: { updatedAt: string | null; publishAt: string | null; enCheck: number; deployReady: boolean };
  /** 인스타 DM AI 답변용 정보 — 손님 페이지의 llms.txt(못 읽으면 null) */
  dmText: string | null;
  /** AI 비서 연결(0032) — 끊지 않은 연결. null 이면 아직 준비 전(SQL 0032) */
  connectors: Connector[] | null;
};

export type Connector = { id: string; label: string; created_at: string; last_used_at: string | null };


type Mode = null | { kind: 'notice'; editing: Notice | null } | { kind: 'off' };

const Svg = ({ d, size = 22 }: { d: React.ReactNode; size?: number }) => (
  <svg viewBox="0 0 24 24" width={size} height={size} fill="none" stroke="currentColor" strokeWidth="1.8"
    strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" focusable="false">{d}</svg>
);
const CAL = <><rect x="3.5" y="5" width="17" height="15.5" rx="2.5" /><path d="M3.5 10h17M8 3v4M16 3v4" /></>;
const MEGA = <><path d="M4 10v4a1 1 0 0 0 1 1h2l5 4V5L7 9H5a1 1 0 0 0-1 1Z" /><path d="M16 9a4 4 0 0 1 0 6" /></>;
const PEN = <><path d="M14.5 5.5l4 4L9 19H5v-4z" /><path d="M12.5 7.5l4 4" /></>;
const EXT = <><path d="M14 4h6v6" /><path d="M20 4 11 13" /><path d="M19 14v5a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1h5" /></>;

async function post(body: Record<string, unknown>): Promise<{ ok: boolean; error?: string }> {
  try {
    const r = await fetch('/api/site', { method: 'POST', headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) });
    const j = (await r.json().catch(() => ({}))) as { error?: string };
    return r.ok ? { ok: true } : { ok: false, error: j.error || `저장하지 못했어요(${r.status})` };
  } catch {
    return { ok: false, error: '인터넷 연결을 확인해 주세요' };
  }
}

/** 손님 페이지 B안 카드의 작은 판 — 미리보기 · 공지 쓰는 중 '손님에게 이렇게 보여요'. */
function NoticeCard({ title, body, offs, small = false }: { title: string; body?: string; offs: OffRange[]; small?: boolean }) {
  return (
    <div className={'site-card' + (small ? ' sm' : '')}>
      <div className="site-card-k">NOTICE · 공지</div>
      <div className="site-card-h">{title}</div>
      {offs.map((r) => (
        <div className="site-card-d" key={r.from}><Svg d={CAL} size={small ? 13 : 15} />{rangeLabel(r.from, r.to)} 휴무</div>
      ))}
      {body ? <p className="site-card-b">{body}</p> : null}
    </div>
  );
}

export default function SiteManager(p: Props) {
  const router = useRouter();
  const [mode, setMode] = useState<Mode>(null);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState('');
  const [showOff, setShowOff] = useState(p.showOff);
  // 공지 입력
  const [title, setTitle] = useState('');
  const [body, setBody] = useState('');
  const [from, setFrom] = useState(p.today);
  const [until, setUntil] = useState(addDays(p.today, 7));
  // AI 비서 연결 — 새로 만든 주소는 이 화면에서 한 번만 보인다
  const [connLabel, setConnLabel] = useState('');
  const [newUrl, setNewUrl] = useState('');
  // 휴무 입력
  const [offFrom, setOffFrom] = useState('');
  const [offTo, setOffTo] = useState('');

  const say = (m: string) => {
    setMsg(m);
    window.setTimeout(() => setMsg(''), 2600);
  };
  const domain = p.siteUrl.replace(/^https:\/\//, '').replace(/\/$/, '');
  const tl = useMemo(() => timeline(p.notices, p.off, p.today), [p.notices, p.off, p.today]);
  // 지금 손님 페이지에 보이는 것 — 공개 함수(0030 site_public)와 같은 기준
  const liveNotices = p.notices.filter((n) => noticeStatus(n, p.today) === 'on');
  const liveOff = showOff ? p.off.filter((r) => offStatus(r, p.today) === 'on') : [];

  const openNotice = (n: Notice | null) => {
    setMode({ kind: 'notice', editing: n });
    setTitle(n?.title ?? '');
    setBody(n?.body ?? '');
    setFrom(n?.show_from ?? p.today);
    setUntil(n?.show_until ?? addDays(p.today, 7));
  };
  const done = (m: string) => {
    setMode(null);
    say(m);
    router.refresh();
  };

  const saveNotice = async () => {
    const c = cleanNotice({ title, body, show_from: from, show_until: until });
    if (!c.ok) return say(c.error);
    setBusy(true);
    const editing = mode && mode.kind === 'notice' ? mode.editing : null;
    const r = await post({ action: 'notice.save', tenant_id: p.tenantId, id: editing?.id, ...c.value });
    setBusy(false);
    if (!r.ok) return say(r.error || '저장하지 못했어요');
    done(c.value.show_from <= p.today ? '저장했어요 — 손님 페이지에 바로 보여요' : `저장했어요 — ${rangeLabel(c.value.show_from, c.value.show_from)}부터 보여요`);
  };
  const deleteNotice = async (n: Notice) => {
    if (!window.confirm(`'${n.title}' 공지를 지울까요?`)) return;
    setBusy(true);
    const r = await post({ action: 'notice.delete', tenant_id: p.tenantId, id: n.id });
    setBusy(false);
    if (!r.ok) return say(r.error || '지우지 못했어요');
    done('공지를 지웠어요');
  };
  const addOff = async () => {
    if (!offFrom) return say('쉬는 첫날을 골라 주세요');
    setBusy(true);
    const r = await post({ action: 'off.add', tenant_id: p.tenantId, from: offFrom, to: offTo || offFrom });
    setBusy(false);
    if (!r.ok) return say(r.error || '저장하지 못했어요');
    setOffFrom('');
    setOffTo('');
    done(showOff ? `넣었어요 — 쉬는 첫날 ${OFF_LEAD_DAYS}일 전부터 손님 페이지에 보여요` : '넣었어요 — 휴무 알리기가 꺼져 있어 손님 페이지엔 안 보여요');
  };
  const removeOff = async (i: TimelineItem) => {
    if (!window.confirm(`${rangeLabel(i.from, i.to)} 휴가를 뺄까요? 설정의 휴무에서도 빠져요`)) return;
    setBusy(true);
    const r = await post({ action: 'off.delete', tenant_id: p.tenantId, from: i.from });
    setBusy(false);
    if (!r.ok) return say(r.error || '빼지 못했어요');
    done('휴가를 뺐어요');
  };
  const copy = async (text: string, done: string) => {
    try {
      await navigator.clipboard.writeText(text);
      say(done);
    } catch {
      say('복사하지 못했어요 — 아래 내용을 길게 눌러 복사해 주세요');
    }
  };
  const createConnector = async () => {
    setBusy(true);
    try {
      const r = await fetch('/api/site', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ action: 'connector.create', tenant_id: p.tenantId, label: connLabel }),
      });
      const j = (await r.json().catch(() => ({}))) as { error?: string; key?: string };
      if (!r.ok || !j.key) return say(j.error || `만들지 못했어요(${r.status})`);
      setNewUrl(`${window.location.origin}/api/mcp/${j.key}`);
      setConnLabel('');
      router.refresh();
    } catch {
      say('인터넷 연결을 확인해 주세요');
    } finally {
      setBusy(false);
    }
  };
  const revokeConnector = async (c: Connector) => {
    if (!window.confirm(`'${c.label || 'AI 비서'}' 연결을 끊을까요? 그 비서는 더는 공지 · 휴무를 바꾸지 못해요`)) return;
    setBusy(true);
    const r = await post({ action: 'connector.revoke', tenant_id: p.tenantId, id: c.id });
    setBusy(false);
    if (!r.ok) return say(r.error || '끊지 못했어요');
    say('연결을 끊었어요');
    router.refresh();
  };
  const toggleOff = async () => {
    const next = !showOff;
    setShowOff(next);
    const r = await post({ action: 'offdays.show', tenant_id: p.tenantId, show: next });
    if (!r.ok) {
      setShowOff(!next);
      return say(r.error || '바꾸지 못했어요');
    }
    say(next ? '휴무를 손님 페이지에 알려요' : '휴무를 손님 페이지에 알리지 않아요');
    router.refresh();
  };

  const row = (i: TimelineItem) => {
    const n = i.kind === 'notice' ? p.notices.find((x) => x.id === i.key) ?? null : null;
    const offHidden = i.kind === 'off' && !showOff;
    return (
      <button
        type="button"
        key={i.kind + i.key}
        className={'li site-row' + (offHidden || i.status === 'past' ? ' site-dim' : '')}
        onClick={() => (n ? openNotice(n) : removeOff(i))}
        disabled={busy}
        aria-label={i.kind === 'notice' ? `${i.title} 공지 고치기` : `${rangeLabel(i.from, i.to)} 휴가 빼기`}
      >
        <span className="site-when">{whenLabel(i)}</span>
        <span className="bd">
          <span className="nm"><span className={'site-kind ' + (i.kind === 'notice' ? 'n' : 'o')}>{i.kind === 'notice' ? '공지' : '휴무'}</span>{i.title}</span>
          {i.kind === 'off' && i.status === 'next' && showOff ? (
            <span className="sub">{rangeLabel(i.visibleFrom!, i.visibleFrom!)}부터 손님 페이지에</span>
          ) : null}
        </span>
        <span className={'site-st ' + i.status}>{offHidden && i.status !== 'past' ? '안 알림' : STATUS_WORD[i.status]}</span>
      </button>
    );
  };

  const editing = mode && mode.kind === 'notice' ? mode.editing : null;
  const contentHref = '/site/content' + (p.sites.length > 1 ? `?t=${p.tenantId}` : '');
  const stamp = (iso: string | null) => {
    const k = kstStamp(iso);
    return k ? `${shortDate(k.date)} ${k.time}` : '';
  };
  const contentSub = p.content.updatedAt
    ? `마지막 저장 ${stamp(p.content.updatedAt)}` + (p.content.publishAt && p.content.publishAt >= p.content.updatedAt
      ? ` · ${domain} 반영 요청함` : p.content.deployReady ? '' : ' · GitHub 가 알아서 반영(늦으면 반나절)')
    : `아직 고친 적 없어요 — 지금 ${domain} 내용 그대로`;

  return (
    <>
      {p.sites.length > 1 ? (
        <div className="fchips" role="tablist" aria-label="매장">
          {p.sites.map((s) => (
            <a key={s.tenant_id} className={'fchip' + (s.tenant_id === p.tenantId ? ' on' : '')} href={`/site?t=${s.tenant_id}`}>{s.label}</a>
          ))}
        </div>
      ) : null}

      {/* 지금 손님 페이지 첫 화면 — 작게 */}
      <div className="card site-prev">
        <div className="ch">지금 {domain} 첫 화면</div>
        <div className="site-mini">
          <div className="site-mini-ava" aria-hidden="true">{(p.name || domain).slice(0, 1)}</div>
          <div className="site-mini-n">{p.name || domain}</div>
          {p.salon ? <div className="site-mini-r">{p.salon}</div> : null}
          {liveNotices.length || liveOff.length ? (
            <NoticeCard small title={liveNotices[0]?.title ?? '휴무 안내'} body={liveNotices[0]?.body} offs={liveOff} />
          ) : (
            <div className="site-mini-none">지금은 보이는 공지가 없어요</div>
          )}
          <span className="site-mini-c">예약하기</span>
        </div>
        <div className="site-open-r">
          <a className="site-open" href={p.siteUrl} target="_blank" rel="noopener noreferrer">열어 보기 <Svg d={EXT} size={14} /></a>
        </div>
      </div>

      <div className="site-acts">
        <button type="button" className={'site-act' + (mode?.kind === 'notice' && !editing ? ' on' : '')} onClick={() => openNotice(null)}>
          <span className="ai"><Svg d={MEGA} /></span>공지 쓰기
        </button>
        <button type="button" className={'site-act' + (mode?.kind === 'off' ? ' on' : '')} onClick={() => setMode({ kind: 'off' })}>
          <span className="ai"><Svg d={CAL} /></span>휴무 넣기
        </button>
        <Link className="site-act" href={contentHref}>
          <span className="ai"><Svg d={PEN} /></span>내용 고치기
        </Link>
      </div>

      {mode?.kind === 'notice' ? (
        <div className="card site-form">
          <div className="ch">{editing ? '공지 고치기' : '새 공지'}</div>
          <div className="fld">
            <label htmlFor="ntc-t">제목</label>
            <input id="ntc-t" value={title} maxLength={TITLE_MAX} onChange={(e) => setTitle(e.target.value)} placeholder="예: 연말 휴무 안내" />
          </div>
          <div className="fld">
            <label htmlFor="ntc-b">내용 (선택)</label>
            <textarea id="ntc-b" rows={3} value={body} maxLength={BODY_MAX} onChange={(e) => setBody(e.target.value)} />
          </div>
          <div className="fld">
            <label>보이는 기간</label>
            <div className="off-add" style={{ marginTop: 0 }}>
              <input type="date" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="보이기 시작하는 날" />
              <span>~</span>
              <input type="date" value={until} min={from || undefined} onChange={(e) => setUntil(e.target.value)} aria-label="보이는 마지막 날" />
            </div>
          </div>
          <div className="site-peek-l">손님에게 이렇게 보여요</div>
          <NoticeCard title={title.trim() || '제목'} body={body.trim()} offs={liveOff} />
          <div className="row2">
            <button type="button" className="btn ghost" onClick={() => setMode(null)} disabled={busy}>취소</button>
            <button type="button" className="btn" onClick={saveNotice} disabled={busy}>{busy ? '저장 중…' : '저장'}</button>
          </div>
          {editing ? (
            <button type="button" className="site-del" onClick={() => deleteNotice(editing)} disabled={busy}>이 공지 지우기</button>
          ) : null}
        </div>
      ) : null}

      {mode?.kind === 'off' ? (
        <div className="card site-form">
          <div className="ch">휴무 넣기</div>
          <div className="off-add" style={{ marginTop: 0 }}>
            <input type="date" value={offFrom} min={p.today} onChange={(e) => setOffFrom(e.target.value)} aria-label="쉬는 첫날" />
            <span>~</span>
            <input type="date" value={offTo} min={offFrom || p.today} onChange={(e) => setOffTo(e.target.value)} aria-label="쉬는 마지막 날" />
          </div>
          <div className="note">하루만 쉬면 마지막 날은 비워 두세요. 설정의 휴무와 같은 목록이라 통계 · 챙길 고객에도 함께 쓰여요.</div>
          <div className="row2">
            <button type="button" className="btn ghost" onClick={() => setMode(null)} disabled={busy}>취소</button>
            <button type="button" className="btn" onClick={addOff} disabled={busy || !offFrom}>{busy ? '넣는 중…' : '기간 넣기'}</button>
          </div>
        </div>
      ) : null}

      <div className="sect-h">손님 페이지 일정 <span className="sect-n">공지 · 휴무</span></div>
      <div className="card">
        {tl.live.length ? tl.live.map(row) : (
          <div className="empty"><div className="empty-t">예정된 공지 · 휴무가 없어요</div><div className="empty-h">위 버튼으로 공지를 쓰거나 휴무를 넣어 보세요</div></div>
        )}
        {tl.past.length ? (
          <details className="site-past">
            <summary className="li"><span className="bd"><span className="sub">지난 공지 · 휴무 {tl.past.length}</span></span><span className="sub">펼치기</span></summary>
            {tl.past.map(row)}
          </details>
        ) : null}
      </div>

      <div className="card" style={{ padding: '4px 15px' }}>
        <div className="crit" style={{ borderTop: 'none' }}>
          <div className="crit-top">
            <div className="crit-nm">손님 페이지에 휴무 알리기</div>
            <button type="button" role="switch" aria-checked={showOff} className={'site-sw' + (showOff ? ' on' : '')} onClick={toggleOff}>
              <span className="sr">{showOff ? '켜짐' : '꺼짐'}</span>
            </button>
          </div>
          <div className="crit-hint">쉬는 첫날 {OFF_LEAD_DAYS}일 전부터 끝날까지 {domain} 에 보여요 · 휴가 기간은 설정의 휴무와 같아요</div>
        </div>
      </div>

      {/* 인스타 DM AI 답변(Meta 비즈니스 에이전트, 12.12 '뮤즈와 연동' 2번) — 쓸 수 있는 계정이면 이 정보를 붙여 넣는다 */}
      <div className="card site-dm">
        <div className="ch">인스타 DM AI 답변용 정보</div>
        <div className="site-dm-in">
          <p className="note" style={{ marginTop: 0 }}>
            인스타그램의 AI 답변(Meta 비즈니스 에이전트)을 켜면 위치 · 예약 · 휴무 같은 DM에 대신 답해요. 아래 정보를 복사해
            인스타 앱 <b>메시지 → 도구</b>의 AI 답변 설정에 붙여 넣으세요. 메뉴가 없으면 아직 이 계정에 열리지 않은 거예요.
          </p>
          {p.dmText ? (
            <>
              <div className="row2">
                <button type="button" className="btn" onClick={() => copy(dmPlain(p.dmText!), '정보를 복사했어요 — 인스타 AI 답변 설정에 붙여 넣으세요')}>정보 복사</button>
                <button type="button" className="btn ghost" onClick={() => copy(p.siteUrl, '웹사이트 주소를 복사했어요')}>웹사이트 주소 복사</button>
              </div>
              <details className="site-dm-pv">
                <summary>복사될 내용 보기</summary>
                <pre>{dmPlain(p.dmText)}</pre>
              </details>
              <div className="crit-hint">공지 · 휴무가 바뀌면 다시 복사해 붙여 주세요 — 인스타는 저절로 바뀌지 않아요. 웹사이트 주소를 넣을 수 있으면 그쪽이 늘 최신이에요.</div>
            </>
          ) : (
            <div className="crit-hint">손님 페이지 요약(llms.txt)을 아직 못 읽었어요 — 다음 배포 뒤 다시 열어 주세요.</div>
          )}
        </div>
      </div>

      {/* AI 비서 연결(MCP, 12.12 '뮤즈와 연동' 3번) — 공지 · 휴무만 말로 맡긴다. 손님 정보는 연결되지 않는다 */}
      <div className="card site-ai">
        <div className="ch">AI 비서 연결</div>
        <div className="site-dm-in">
          <p className="note" style={{ marginTop: 0 }}>
            뮤즈 · Claude 같은 AI 비서에게 &ldquo;다음 주 화요일 휴무 넣어줘&rdquo;, &ldquo;연말 공지 올려줘&rdquo;처럼 말로 맡길 수 있어요.
            비서가 다룰 수 있는 건 손님 페이지의 <b>공지 · 휴무뿐</b>이에요 — 손님 정보 · 통계는 연결되지 않아요.
          </p>
          {p.connectors === null ? (
            <div className="crit-hint">준비 중이에요 — 운영자가 SQL 0032 를 실행하면 쓸 수 있어요</div>
          ) : (
            <>
              {p.connectors.map((c) => (
                <div className="off-r" key={c.id}>
                  <span>{c.label || 'AI 비서'} · {stamp(c.created_at)} 연결{c.last_used_at ? ` · 마지막 사용 ${stamp(c.last_used_at)}` : ' · 아직 안 씀'}</span>
                  <button type="button" className="off-x" onClick={() => revokeConnector(c)} disabled={busy}>끊기</button>
                </div>
              ))}
              {newUrl ? (
                <div className="site-key">
                  <div className="site-key-l">새 연결 주소 — 지금 한 번만 보여요</div>
                  <code>{newUrl}</code>
                  <div className="row2">
                    <button type="button" className="btn" onClick={() => copy(newUrl, '연결 주소를 복사했어요')}>주소 복사</button>
                    <button type="button" className="btn ghost" onClick={() => setNewUrl('')}>닫기</button>
                  </div>
                  <ol className="site-key-how">
                    <li><b>뮤즈</b>: 설정 → 커넥터 → 직접 추가(사용자 지정) → 이 주소 붙여넣기</li>
                    <li><b>Claude</b>: 설정 → 커넥터 → 사용자 지정 커넥터 추가 → 이 주소 붙여넣기</li>
                  </ol>
                  <div className="crit-hint">비밀번호처럼 다뤄 주세요 — 이 주소를 아는 사람은 공지 · 휴무를 바꿀 수 있어요. 새어 나갔으면 위에서 &lsquo;끊기&rsquo;.</div>
                </div>
              ) : (
                <div className="site-key-new">
                  <input value={connLabel} maxLength={40} onChange={(e) => setConnLabel(e.target.value)} placeholder="이름(예: 뮤즈, Claude)" aria-label="연결 이름" />
                  <button type="button" className="btn" onClick={createConnector} disabled={busy}>연결 주소 만들기</button>
                </div>
              )}
            </>
          )}
        </div>
      </div>

      <div className="card">
        <Link className="li li-link" href={contentHref}>
          <span className="bd">
            <span className="nm">페이지 내용{p.content.enCheck ? <span className="site-en">영어도 확인 {p.content.enCheck}</span> : null}</span>
            <span className="sub">소개 문구 · 시술 · 소개 글 · 자주 묻는 질문 · 찾아오시는 길 · 예약 링크</span>
            <span className="sub">{contentSub}</span>
          </span>
          <span className="rt" aria-hidden="true">›</span>
        </Link>
      </div>

      {msg ? <div className="toast" role="status">{msg}</div> : null}
    </>
  );
}
