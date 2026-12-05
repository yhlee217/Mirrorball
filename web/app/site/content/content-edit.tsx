'use client';

import { useMemo, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  EN_KEY_WORD, LIMIT, cleanContent, markEnCheck,
  type EnKey, type Faq, type Lang, type SiteContent, type Spec,
} from '@/lib/site-content';

/**
 * 손님 페이지 내용 고치기(개선 계획 v18 P1) — 한국어 칸 → 예약 · 인스타 → 영어판(접어 둠). 저장하면 배포를 바로 한 번 돌린다.
 * 한국어를 고친 칸은 영어판에 '영어도 확인'이 붙는다 — 영어 칸을 고치거나 '확인했어요'를 누르면 빠진다.
 */
type Props = { tenantId: string; siteUrl: string; initial: SiteContent; deployReady: boolean };

function move<T>(xs: T[], i: number, d: -1 | 1): T[] {
  const j = i + d;
  if (j < 0 || j >= xs.length) return xs;
  const out = [...xs];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

function RowTools({ i, n, onMove, onDel }: { i: number; n: number; onMove: (d: -1 | 1) => void; onDel: () => void }) {
  return (
    <div className="ce-tools">
      <button type="button" className="ce-mini" onClick={() => onMove(-1)} disabled={i === 0} aria-label="위로">↑</button>
      <button type="button" className="ce-mini" onClick={() => onMove(1)} disabled={i === n - 1} aria-label="아래로">↓</button>
      <button type="button" className="ce-mini del" onClick={onDel}>지우기</button>
    </div>
  );
}

/** 한 언어의 칸들 — 한국어 · 영어판이 같은 모양이다. */
function LangFields({ v, set, lang, check, onConfirm }: {
  v: Lang;
  set: (next: Lang, key: EnKey) => void;
  lang: 'ko' | 'en';
  check?: EnKey[];
  onConfirm?: (k: EnKey) => void;
}) {
  const en = lang === 'en';
  const Head = ({ k, children }: { k: EnKey; children: React.ReactNode }) => (
    <div className="ce-h">
      <span>{children}</span>
      {check?.includes(k) ? (
        <>
          <span className="site-en">영어도 확인</span>
          <button type="button" className="ce-ok" onClick={() => onConfirm?.(k)}>확인했어요</button>
        </>
      ) : null}
    </div>
  );
  const spec = (i: number, s: Partial<Spec>) => set({ ...v, specialties: v.specialties.map((x, j) => (j === i ? { ...x, ...s } : x)) }, 'specialties');
  const faq = (i: number, f: Partial<Faq>) => set({ ...v, faq: v.faq.map((x, j) => (j === i ? { ...x, ...f } : x)) }, 'faq');
  return (
    <>
      <div className="card ce-card">
        <Head k="tagline">{en ? 'Tagline · 소개 문구' : '소개 문구'}</Head>
        <textarea rows={4} value={v.tagline} maxLength={LIMIT.tagline} onChange={(e) => set({ ...v, tagline: e.target.value }, 'tagline')}
          aria-label={en ? '영어 소개 문구' : '소개 문구'} />
        <div className="note">이름 아래 첫 문장이에요. 줄을 바꾸면 페이지에서도 줄이 바뀌어요.</div>
      </div>

      <div className="card ce-card">
        <Head k="specialties">{en ? 'Specialties · 시술' : '시술'}</Head>
        {v.specialties.map((s, i) => (
          <div className="ce-item" key={i}>
            <input value={s.name} maxLength={LIMIT.specName} placeholder="시술 이름" onChange={(e) => spec(i, { name: e.target.value })}
              aria-label={`시술 ${i + 1} 이름`} />
            <textarea rows={4} value={s.desc} maxLength={LIMIT.specDesc} placeholder="설명" onChange={(e) => spec(i, { desc: e.target.value })}
              aria-label={`시술 ${i + 1} 설명`} />
            <label className="ce-sig">
              <input type="checkbox" checked={!!s.signature} onChange={(e) => spec(i, { signature: e.target.checked })} /> 시그니처로 표시
            </label>
            <RowTools i={i} n={v.specialties.length}
              onMove={(d) => set({ ...v, specialties: move(v.specialties, i, d) }, 'specialties')}
              onDel={() => set({ ...v, specialties: v.specialties.filter((_, j) => j !== i) }, 'specialties')} />
          </div>
        ))}
        {v.specialties.length < LIMIT.specs ? (
          <button type="button" className="ce-add" onClick={() => set({ ...v, specialties: [...v.specialties, { name: '', desc: '' }] }, 'specialties')}>
            ＋ 시술 더하기
          </button>
        ) : null}
      </div>

      <div className="card ce-card">
        <Head k="about">{en ? 'About · 소개 글' : '소개 글'}</Head>
        {v.about.map((a, i) => (
          <div className="ce-item" key={i}>
            <input value={a} maxLength={LIMIT.about} onChange={(e) => set({ ...v, about: v.about.map((x, j) => (j === i ? e.target.value : x)) }, 'about')}
              aria-label={`소개 글 ${i + 1}`} />
            <RowTools i={i} n={v.about.length}
              onMove={(d) => set({ ...v, about: move(v.about, i, d) }, 'about')}
              onDel={() => set({ ...v, about: v.about.filter((_, j) => j !== i) }, 'about')} />
          </div>
        ))}
        {v.about.length < LIMIT.abouts ? (
          <button type="button" className="ce-add" onClick={() => set({ ...v, about: [...v.about, ''] }, 'about')}>＋ 한 줄 더하기</button>
        ) : null}
      </div>

      <div className="card ce-card">
        <Head k="faq">{en ? 'FAQ · 자주 묻는 질문' : '자주 묻는 질문'}</Head>
        {v.faq.map((f, i) => (
          <div className="ce-item" key={i}>
            <input value={f.q} maxLength={LIMIT.faqQ} placeholder="질문" onChange={(e) => faq(i, { q: e.target.value })} aria-label={`질문 ${i + 1}`} />
            <textarea rows={4} value={f.a} maxLength={LIMIT.faqA} placeholder="답" onChange={(e) => faq(i, { a: e.target.value })} aria-label={`답 ${i + 1}`} />
            <RowTools i={i} n={v.faq.length}
              onMove={(d) => set({ ...v, faq: move(v.faq, i, d) }, 'faq')}
              onDel={() => set({ ...v, faq: v.faq.filter((_, j) => j !== i) }, 'faq')} />
          </div>
        ))}
        {v.faq.length < LIMIT.faqs ? (
          <button type="button" className="ce-add" onClick={() => set({ ...v, faq: [...v.faq, { q: '', a: '' }] }, 'faq')}>＋ 질문 더하기</button>
        ) : null}
        {!en ? <div className="note">검색 · AI 답변에 그대로 쓰이는 칸이에요. 손님이 실제로 묻는 말로 적어 주세요.</div> : null}
      </div>

      <div className="card ce-card">
        <Head k="location">{en ? 'Location · 주소 · 찾아오시는 길' : '주소 · 찾아오시는 길'}</Head>
        <div className="fld">
          <label>주소</label>
          <input value={v.location.address} maxLength={LIMIT.address} onChange={(e) => set({ ...v, location: { ...v.location, address: e.target.value } }, 'location')} />
        </div>
        <div className="fld" style={{ marginBottom: 0 }}>
          <label>찾아오시는 길</label>
          <textarea rows={2} value={v.location.directions} maxLength={LIMIT.directions}
            onChange={(e) => set({ ...v, location: { ...v.location, directions: e.target.value } }, 'location')} />
        </div>
      </div>
    </>
  );
}

export default function ContentEdit({ tenantId, siteUrl, initial, deployReady }: Props) {
  const router = useRouter();
  const [c, setC] = useState<SiteContent>(initial);
  const [enDone, setEnDone] = useState<EnKey[]>([]);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState('');
  const domain = siteUrl.replace(/^https:\/\//, '').replace(/\/$/, '');

  // 영어도 확인할 칸 — 한국어를 고친 칸(처음과 견줘) + 전에 남은 것 − 이번에 영어를 고쳤거나 확인한 것
  const check = useMemo(
    () => (c.en ? markEnCheck(initial, c, initial.en_check ?? []).filter((k) => !enDone.includes(k)) : []),
    [c, initial, enDone],
  );
  const dirty = JSON.stringify(c) !== JSON.stringify(initial) || enDone.length > 0;

  const say = (m: string) => {
    setMsg(m);
    window.setTimeout(() => setMsg(''), 3200);
  };
  const setKo = (next: Lang) => setC((s) => ({ ...s, ...next }));
  const setEn = (next: Lang, key: EnKey) => {
    setC((s) => ({ ...s, en: next }));
    setEnDone((d) => (d.includes(key) ? d : [...d, key]));
  };

  async function save() {
    const v = cleanContent({ ...c, en_check: check });
    if (!v.ok) return say(v.error);
    setSaving(true);
    try {
      const r = await fetch('/api/site', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({ action: 'content.save', tenant_id: tenantId, content: v.value }),
      });
      const j = (await r.json().catch(() => ({}))) as { error?: string; published?: boolean };
      if (!r.ok) return say(j.error || `저장하지 못했어요(${r.status})`);
      say(j.published
        ? `저장했어요 — 1~3분 뒤 ${domain} 에 반영돼요`
        : `저장했어요 — ${deployReady ? '배포를 돌리지 못해' : '배포 토큰이 없어'} 다음 배포 때 반영돼요`);
      router.refresh();
    } catch {
      say('인터넷 연결을 확인해 주세요');
    } finally {
      setSaving(false);
    }
  }

  const ko: Lang = { tagline: c.tagline, specialties: c.specialties, about: c.about, faq: c.faq, location: c.location };
  return (
    <>
      <div className="tip" style={{ marginTop: 0, marginBottom: 13 }}>
        저장하면 {deployReady ? `1~3분 뒤 ${domain} 에 반영돼요` : `다음 배포 때 ${domain} 에 반영돼요(배포 토큰을 넣으면 바로)`}. 사진 · 이름 · 디자인은 여기서 바꾸지 않아요.
      </div>

      <LangFields v={ko} set={(next) => setKo(next)} lang="ko" />

      <div className="card ce-card">
        <div className="ce-h"><span>예약 · 인스타</span></div>
        <div className="fld">
          <label>예약 링크(네이버 예약 등)</label>
          <input type="url" value={c.booking_url} maxLength={LIMIT.booking} onChange={(e) => setC((s) => ({ ...s, booking_url: e.target.value }))} />
        </div>
        <div className="fld" style={{ marginBottom: 0 }}>
          <label>인스타 계정</label>
          <input value={c.instagram} maxLength={31} onChange={(e) => setC((s) => ({ ...s, instagram: e.target.value }))} placeholder="hayewoni" />
        </div>
      </div>

      {c.en ? (
        <details className="card ce-en" open={check.length > 0}>
          <summary className="li">
            <span className="bd">
              <span className="nm">영어판 ({domain}/en/){check.length ? <span className="site-en">영어도 확인 {check.length}</span> : null}</span>
              <span className="sub">{check.length ? check.map((k) => EN_KEY_WORD[k]).join(' · ') : '외국인 손님용 — 한국어를 고치면 여기에 표시돼요'}</span>
            </span>
            <span className="rt" aria-hidden="true">펼치기</span>
          </summary>
          <div className="ce-en-in">
            <LangFields v={c.en} set={setEn} lang="en" check={check}
              onConfirm={(k) => setEnDone((d) => (d.includes(k) ? d : [...d, k]))} />
          </div>
        </details>
      ) : null}

      <div className="savebar">
        <button type="button" className="primary" style={{ maxWidth: 'none', marginTop: 0 }} onClick={save} disabled={saving || !dirty}>
          {saving ? '저장 중…' : dirty ? '저장' : '고친 것 없음'}
        </button>
      </div>
      {msg ? <div className="toast" role="status">{msg}</div> : null}
    </>
  );
}
