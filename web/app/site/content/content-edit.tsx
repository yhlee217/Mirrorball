'use client';

import { useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useRouter } from 'next/navigation';
import {
  EN_KEY_WORD, LIMIT, PHOTOS_MAX, cleanContent, markEnCheck, photoUrl,
  type EnKey, type Faq, type Lang, type Photo, type SiteContent, type Spec,
} from '@/lib/site-content';
import { shrinkPhoto } from '@/lib/photo-shrink';

const SB = process.env.NEXT_PUBLIC_SUPABASE_URL ?? '';

/**
 * 손님 페이지 내용 고치기(개선 계획 v18 P1) — 손님 화면(hayewoni.com, templates/profile.html.j2)과 같은 모양 · 순서로 그리고,
 * 점선 칸을 누르면 그 자리에서 고친다(12.5 운영자 요청 '너무 생긴 게 달라서 불편 — 사용자 화면이랑 비슷한 UI 에서 수정만').
 * 이름 · 직함 · 매장은 보이기만 한다(view, 배포가 content.json 에 함께 올린다). 사진(프로필 · 작업)은 여기서 올린다 — 폰에서
 * 줄여(lib/photo-shrink) /api/site/photo 로. 저장소에 있던 예전 프로필 사진(네이버 예약)은 앱 보안 정책(img-src)상 그리지 않고
 * 첫 글자로 둔다. 한국어를 고친 칸은 English 쪽에 '영어도 확인'이 붙는다.
 */
export type View = {
  display_name: string;
  korean_name: string;
  role: string;
  salon: string;
  portfolio_labels: string[];
  en?: { role?: string; salon?: string; portfolio_labels?: string[] };
};
type Props = { tenantId: string; siteUrl: string; initial: SiteContent; view: View; deployReady: boolean };

/** 손님 화면의 글자(core.py UI)와 같다 — 테스트가 맞춰 본다. */
export const UI = {
  ko: {
    book: '예약하기', dm_hint: '문의는 인스타그램 DM으로 편하게 주세요', h2_specialties: '전문 시술', h2_about: '소개',
    h2_portfolio: '작업', h2_faq: '자주 묻는 질문', h2_location: '오시는 길', lab_salon: '매장', lab_address: '주소',
    lab_booking: '예약', lab_directions: '찾아오시는 길', booking_link: '네이버 예약', booking_channels: ' · 카카오톡 채널 · 인스타 DM',
  },
  en: {
    book: 'Book Now', dm_hint: 'Feel free to reach out via Instagram DM', h2_specialties: 'Specialties', h2_about: 'About',
    h2_portfolio: 'Work', h2_faq: 'FAQ', h2_location: 'Location', lab_salon: 'Salon', lab_address: 'Address',
    lab_booking: 'Booking', lab_directions: 'Getting here', booking_link: 'Naver booking',
    booking_channels: ' · KakaoTalk channel · Instagram DM',
  },
} as const;

function move<T>(xs: T[], i: number, d: -1 | 1): T[] {
  const j = i + d;
  if (j < 0 || j >= xs.length) return xs;
  const out = [...xs];
  [out[i], out[j]] = [out[j], out[i]];
  return out;
}

/** 손님 화면의 글자 모양 그대로 고치는 칸 — 글이 길면 칸이 따라 길어진다. */
function Edit({ value, onChange, className = '', max, label, placeholder, onFocus }: {
  value: string;
  onChange: (v: string) => void;
  className?: string;
  max: number;
  label: string;
  placeholder?: string;
  onFocus?: () => void;
}) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${el.scrollHeight}px`;
  }, [value]);
  return (
    <textarea ref={ref} rows={1} className={'pe-in ' + className} value={value} maxLength={max} aria-label={label}
      placeholder={placeholder} onFocus={onFocus} onChange={(e) => onChange(e.target.value)} />
  );
}

function Tools({ i, n, onMove, onDel, what, flat = false }: {
  i: number; n: number; onMove: (d: -1 | 1) => void; onDel: () => void; what: string; flat?: boolean;
}) {
  return (
    <div className="pe-tools">
      <button type="button" className="ce-mini" onClick={() => onMove(-1)} disabled={i === 0} aria-label={`${what} ${flat ? '앞으로' : '위로'}`}>{flat ? '←' : '↑'}</button>
      <button type="button" className="ce-mini" onClick={() => onMove(1)} disabled={i === n - 1} aria-label={`${what} ${flat ? '뒤로' : '아래로'}`}>{flat ? '→' : '↓'}</button>
      <button type="button" className="ce-mini del" onClick={onDel}>{what} 지우기</button>
    </div>
  );
}

export default function ContentEdit({ tenantId, siteUrl, initial, view, deployReady }: Props) {
  const router = useRouter();
  const [c, setC] = useState<SiteContent>(initial);
  const [lang, setLang] = useState<'ko' | 'en'>('ko');
  const [focus, setFocus] = useState('');
  const [enDone, setEnDone] = useState<EnKey[]>([]);
  const [saving, setSaving] = useState(false);
  const [busy, setBusy] = useState('');
  const [msg, setMsg] = useState('');
  const domain = siteUrl.replace(/^https:\/\//, '').replace(/\/$/, '');

  // 영어도 확인할 칸 — 한국어를 고친 칸(처음과 견줘) + 전에 남은 것 − 이번에 영어를 고쳤거나 확인한 것
  const check = useMemo(
    () => (c.en ? markEnCheck(initial, c, initial.en_check ?? []).filter((k) => !enDone.includes(k)) : []),
    [c, initial, enDone],
  );
  const dirty = JSON.stringify(c) !== JSON.stringify(initial) || enDone.length > 0;
  const en = lang === 'en' && !!c.en;
  const t = UI[en ? 'en' : 'ko'];
  const v: Lang = en
    ? c.en!
    : { tagline: c.tagline, specialties: c.specialties, about: c.about, faq: c.faq, location: c.location };

  const say = (m: string) => {
    setMsg(m);
    window.setTimeout(() => setMsg(''), 3200);
  };
  const set = (next: Partial<Lang>, key: EnKey) => {
    if (en) {
      setC((s) => ({ ...s, en: { ...s.en!, ...next } }));
      setEnDone((d) => (d.includes(key) ? d : [...d, key]));
    } else {
      setC((s) => ({ ...s, ...next }));
    }
  };
  const spec = (i: number, s: Partial<Spec>) => set({ specialties: v.specialties.map((x, j) => (j === i ? { ...x, ...s } : x)) }, 'specialties');
  const faq = (i: number, f: Partial<Faq>) => set({ faq: v.faq.map((x, j) => (j === i ? { ...x, ...f } : x)) }, 'faq');
  const mark = (k: EnKey) => (en && check.includes(k) ? (
    <>
      <span className="site-en">영어도 확인</span>
      <button type="button" className="ce-ok" onClick={() => setEnDone((d) => (d.includes(k) ? d : [...d, k]))}>확인했어요</button>
    </>
  ) : null);

  /** 폰에서 줄여 올린다 — 버킷 경로를 돌려준다. */
  async function upload(file: File): Promise<string> {
    const blob = await shrinkPhoto(file);
    const fd = new FormData();
    fd.append('tenant_id', tenantId);
    fd.append('file', blob, 'photo.jpg');
    const r = await fetch('/api/site/photo', { method: 'POST', body: fd });
    const j = (await r.json().catch(() => ({}))) as { error?: string; path?: string };
    if (!r.ok || !j.path) throw new Error(j.error || `사진을 올리지 못했어요(${r.status})`);
    return j.path;
  }
  async function pickProfile(files: FileList | null) {
    const f = files?.[0];
    if (!f) return;
    setBusy('profile');
    try {
      const path = await upload(f);
      setC((s) => ({ ...s, photo: path }));
      say('사진을 올렸어요 — 저장하면 손님 페이지에도 바뀌어요');
    } catch (e) {
      say((e as Error).message);
    } finally {
      setBusy('');
    }
  }
  async function pickWork(files: FileList | null) {
    const list = Array.from(files ?? []).slice(0, PHOTOS_MAX - (c.photos?.length ?? 0));
    if (!list.length) return;
    try {
      for (let i = 0; i < list.length; i++) {
        setBusy(`올리는 중 ${i + 1}/${list.length}`);
        const path = await upload(list[i]);
        setC((s) => ({ ...s, photos: [...(s.photos ?? []), { img: path, caption: '' }] }));
      }
      say('사진을 올렸어요 — 사진 아래 한 줄(시술 이름)을 적고 저장해 주세요');
    } catch (e) {
      say((e as Error).message);
    } finally {
      setBusy('');
    }
  }
  const photos = c.photos ?? [];
  const sel = /^p\d+$/.test(focus) && Number(focus.slice(1)) < photos.length ? Number(focus.slice(1)) : null;
  const setPhoto = (i: number, p: Partial<Photo>) =>
    setC((s) => ({ ...s, photos: (s.photos ?? []).map((x, j) => (j === i ? { ...x, ...p } : x)) }));

  async function save() {
    const out = cleanContent({ ...c, en_check: check });
    if (!out.ok) return say(out.error);
    setSaving(true);
    try {
      const r = await fetch('/api/site', {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        // 사진 칸은 비어 있어도 보낸다 — 서버가 '사진을 뺐다'와 '사진 칸을 모르는 예전 화면'을 가른다.
        body: JSON.stringify({
          action: 'content.save', tenant_id: tenantId,
          content: { ...out.value, photo: out.value.photo ?? '', photos: out.value.photos ?? [] },
        }),
      });
      const j = (await r.json().catch(() => ({}))) as { error?: string; published?: boolean };
      if (!r.ok) return say(j.error || `저장하지 못했어요(${r.status})`);
      say(j.published
        ? `저장했어요 — 1~3분 뒤 ${domain} 에 반영돼요`
        : `저장했어요 — GitHub 가 알아서 ${domain} 에 반영해요(늦으면 반나절 — 바로 하려면 배포 토큰)`);
      router.refresh();
    } catch {
      say('인터넷 연결을 확인해 주세요');
    } finally {
      setSaving(false);
    }
  }

  const role = (en ? view.en?.role : view.role) || view.role;
  const salon = (en ? view.en?.salon : view.salon) || view.salon;
  const labels = (en ? view.en?.portfolio_labels : view.portfolio_labels) ?? view.portfolio_labels;

  return (
    <>
      <div className="pe-top">
        <div className="pe-tabs" role="tablist" aria-label="언어">
          <button type="button" role="tab" aria-selected={!en} className={!en ? 'on' : ''} onClick={() => setLang('ko')}>한국어</button>
          {c.en ? (
            <button type="button" role="tab" aria-selected={en} className={en ? 'on' : ''} onClick={() => setLang('en')}>
              English{check.length ? <span className="pe-n">{check.length}</span> : null}
            </button>
          ) : null}
        </div>
        <div className="pe-hint">
          {en && check.length
            ? `한국어를 고친 칸: ${check.map((k) => EN_KEY_WORD[k]).join(' · ')} — 영어도 확인해 주세요`
            : `점선 칸을 누르면 바로 고쳐져요 · 저장하면 ${deployReady ? '1~3분 뒤' : 'GitHub 가 알아서(늦으면 반나절)'} ${domain} 에 반영`}
        </div>
      </div>

      <div className="pe-wrap">
        <header className="pe-h">
          <label className={'pe-ava' + (c.photo ? ' has' : '')} aria-label="프로필 사진 바꾸기">
            {c.photo ? <img src={photoUrl(SB, c.photo)} alt="" /> : <span aria-hidden="true">{(view.display_name || domain).slice(0, 1)}</span>}
            <input type="file" accept="image/*" hidden disabled={!!busy} onChange={(e) => { pickProfile(e.target.files); e.target.value = ''; }} />
            <span className="pe-ava-cam">{busy === 'profile' ? '…' : '사진'}</span>
          </label>
          <div className="pe-ava-note">
            {c.photo ? (
              <button type="button" className="pe-link" onClick={() => setC((s) => ({ ...s, photo: '' }))}>원래 사진(네이버 예약)으로</button>
            ) : '지금은 네이버 예약 사진이 보여요 · 동그라미를 눌러 바꿔요'}
          </div>
          <h1>{view.display_name}</h1>
          {view.korean_name ? <div className="pe-ko">{view.korean_name}</div> : null}
          {role ? <div className="pe-role">{role}</div> : null}
          {salon ? <div className="pe-salon">{salon}</div> : null}
          <div className="pe-mark">{mark('tagline')}</div>
          <Edit className="pe-tagline" value={v.tagline} max={LIMIT.tagline} label="소개 문구"
            onChange={(x) => set({ tagline: x }, 'tagline')} />
        </header>

        <div className="pe-cta" aria-hidden="true">
          <span className="pe-btn pri">{t.book}</span>
          <span className="pe-btn ghost">Instagram</span>
        </div>
        {!en ? (
          <div className="pe-links">
            <label>예약 링크
              <input type="url" value={c.booking_url} maxLength={LIMIT.booking} onChange={(e) => setC((s) => ({ ...s, booking_url: e.target.value }))} />
            </label>
            <label>인스타 @
              <input value={c.instagram} maxLength={31} onChange={(e) => setC((s) => ({ ...s, instagram: e.target.value }))} />
            </label>
          </div>
        ) : null}
        <div className="pe-dm">{t.dm_hint}</div>

        <section>
          <div className="pe-eye">Specialties</div>
          <h2>{t.h2_specialties}{mark('specialties')}</h2>
          {v.specialties.map((s, i) => (
            <div className="pe-spec" key={i}>
              <div className="pe-name-row">
                <Edit className="pe-name" value={s.name} max={LIMIT.specName} label={`시술 ${i + 1} 이름`} placeholder="시술 이름"
                  onFocus={() => setFocus(`s${i}`)} onChange={(x) => spec(i, { name: x })} />
                <button type="button" className={'pe-sig' + (s.signature ? ' on' : '')} aria-pressed={!!s.signature}
                  onClick={() => spec(i, { signature: !s.signature })} title="시그니처 표시">signature</button>
              </div>
              <Edit className="pe-desc" value={s.desc} max={LIMIT.specDesc} label={`시술 ${i + 1} 설명`} placeholder="설명"
                onFocus={() => setFocus(`s${i}`)} onChange={(x) => spec(i, { desc: x })} />
              {focus === `s${i}` ? (
                <Tools i={i} n={v.specialties.length} what="시술"
                  onMove={(d) => { set({ specialties: move(v.specialties, i, d) }, 'specialties'); setFocus(`s${i + d}`); }}
                  onDel={() => { set({ specialties: v.specialties.filter((_, j) => j !== i) }, 'specialties'); setFocus(''); }} />
              ) : null}
            </div>
          ))}
          {v.specialties.length < LIMIT.specs ? (
            <button type="button" className="pe-add" onClick={() => { set({ specialties: [...v.specialties, { name: '', desc: '' }] }, 'specialties'); setFocus(`s${v.specialties.length}`); }}>
              ＋ 시술 더하기
            </button>
          ) : null}
        </section>

        <section>
          <div className="pe-eye">About</div>
          <h2>{t.h2_about}{mark('about')}</h2>
          <ul className="pe-about">
            {v.about.map((a, i) => (
              <li key={i}>
                <Edit value={a} max={LIMIT.about} label={`소개 글 ${i + 1}`} onFocus={() => setFocus(`a${i}`)}
                  onChange={(x) => set({ about: v.about.map((y, j) => (j === i ? x : y)) }, 'about')} />
                {focus === `a${i}` ? (
                  <Tools i={i} n={v.about.length} what="줄"
                    onMove={(d) => { set({ about: move(v.about, i, d) }, 'about'); setFocus(`a${i + d}`); }}
                    onDel={() => { set({ about: v.about.filter((_, j) => j !== i) }, 'about'); setFocus(''); }} />
                ) : null}
              </li>
            ))}
          </ul>
          {v.about.length < LIMIT.abouts ? (
            <button type="button" className="pe-add" onClick={() => { set({ about: [...v.about, ''] }, 'about'); setFocus(`a${v.about.length}`); }}>＋ 한 줄 더하기</button>
          ) : null}
        </section>

        <section>
          <div className="pe-eye">Portfolio</div>
          <h2>{t.h2_portfolio}</h2>
          {photos.length ? (
            <>
              {/* 손님 화면과 같은 3칸 격자(손님은 누르면 크게 본다) — 여기선 누르면 아래에서 설명 · 순서를 고친다 */}
              <div className="pe-pho">
                {photos.map((ph, i) => (
                  <button type="button" key={ph.img} className={'pe-ph' + (sel === i ? ' on' : '')} aria-pressed={sel === i}
                    aria-label={`작업 사진 ${i + 1} 고르기`} onClick={() => setFocus(sel === i ? '' : `p${i}`)}>
                    <img src={photoUrl(SB, ph.img)} alt="" />
                    <span className="pe-ph-cap">{(en ? ph.caption_en || ph.caption : ph.caption) || '설명 없음'}</span>
                  </button>
                ))}
              </div>
              {sel !== null ? (
                <div className="pe-ph-edit">
                  <img src={photoUrl(SB, photos[sel].img)} alt="" />
                  <Edit className="pe-cap" value={en ? photos[sel].caption_en ?? '' : photos[sel].caption}
                    max={en ? LIMIT.captionEn : LIMIT.caption} label={`작업 사진 ${sel + 1} 설명`}
                    placeholder={en ? photos[sel].caption || 'caption' : '시술 이름(예: 레이어드컷)'}
                    onChange={(x) => setPhoto(sel, en ? { caption_en: x } : { caption: x })} />
                  {!en ? (
                    <Tools i={sel} n={photos.length} what="사진" flat
                      onMove={(d) => { setC((s) => ({ ...s, photos: move(s.photos ?? [], sel, d) })); setFocus(`p${sel + d}`); }}
                      onDel={() => { setC((s) => ({ ...s, photos: (s.photos ?? []).filter((_, j) => j !== sel) })); setFocus(''); }} />
                  ) : null}
                </div>
              ) : (
                <div className="pe-ro">사진을 누르면 아래에서 설명을 적거나 순서를 바꿔요 · 손님 화면에선 누르면 크게 보여요</div>
              )}
            </>
          ) : (
            <div className="pe-gal pe-dim">{labels.map((l, i) => <div key={i}>{l}</div>)}</div>
          )}
          {!en && photos.length < PHOTOS_MAX ? (
            <label className={'pe-add pe-up' + (busy && busy !== 'profile' ? ' busy' : '')}>
              {busy && busy !== 'profile' ? busy : `＋ 작업 사진 올리기 (${photos.length}/${PHOTOS_MAX})`}
              <input type="file" accept="image/*" multiple hidden disabled={!!busy}
                onChange={(e) => { pickWork(e.target.files); e.target.value = ''; }} />
            </label>
          ) : null}
          <div className="pe-ro">
            {photos.length ? '' : '사진을 올리면 이 자리가 사진으로 바뀌어요(지금 손님 화면엔 준비 문구가 보여요). '}
            손님 얼굴이 나온 사진은 그 손님이 동의한 것만 올려 주세요. 사진 속 위치 정보는 지우고 올라가요.
          </div>
        </section>

        <section>
          <div className="pe-eye">FAQ</div>
          <h2>{t.h2_faq}{mark('faq')}</h2>
          {v.faq.map((f, i) => (
            <div className="pe-faq" key={i}>
              <div className="pe-q-row">
                <span className="pe-qmark">Q.</span>
                <Edit className="pe-q" value={f.q} max={LIMIT.faqQ} label={`질문 ${i + 1}`} placeholder="질문"
                  onFocus={() => setFocus(`f${i}`)} onChange={(x) => faq(i, { q: x })} />
              </div>
              <Edit className="pe-a" value={f.a} max={LIMIT.faqA} label={`답 ${i + 1}`} placeholder="답"
                onFocus={() => setFocus(`f${i}`)} onChange={(x) => faq(i, { a: x })} />
              {focus === `f${i}` ? (
                <Tools i={i} n={v.faq.length} what="질문"
                  onMove={(d) => { set({ faq: move(v.faq, i, d) }, 'faq'); setFocus(`f${i + d}`); }}
                  onDel={() => { set({ faq: v.faq.filter((_, j) => j !== i) }, 'faq'); setFocus(''); }} />
              ) : null}
            </div>
          ))}
          {v.faq.length < LIMIT.faqs ? (
            <button type="button" className="pe-add" onClick={() => { set({ faq: [...v.faq, { q: '', a: '' }] }, 'faq'); setFocus(`f${v.faq.length}`); }}>＋ 질문 더하기</button>
          ) : null}
        </section>

        <section>
          <div className="pe-eye">Location</div>
          <h2>{t.h2_location}{mark('location')}</h2>
          <div className="pe-loc">
            <span className="pe-lab">{t.lab_salon}</span>{salon}
            <span className="pe-lab">{t.lab_address}</span>
            <Edit value={v.location.address} max={LIMIT.address} label="주소" onChange={(x) => set({ location: { ...v.location, address: x } }, 'location')} />
            <span className="pe-lab">{t.lab_booking}</span><span className="pe-acc">{t.booking_link}</span>{t.booking_channels}
            <span className="pe-lab">{t.lab_directions}</span>
            <Edit value={v.location.directions} max={LIMIT.directions} label="찾아오시는 길"
              onChange={(x) => set({ location: { ...v.location, directions: x } }, 'location')} />
          </div>
        </section>

        <footer className="pe-f">@{c.instagram}</footer>
      </div>

      <div className="savebar">
        <button type="button" className="primary" style={{ maxWidth: 'none', marginTop: 0 }} onClick={save} disabled={saving || !dirty}>
          {saving ? '저장 중…' : dirty ? '저장' : '고친 것 없음'}
        </button>
      </div>
      {msg ? <div className="toast" role="status">{msg}</div> : null}
    </>
  );
}
