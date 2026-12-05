/**
 * 손님 페이지 내용 고치기(개선 계획 v18 P1) — 앱이 고치는 칸과 입력 검사. 화면(/site/content) · API(/api/site)가 같은 기준.
 *
 * 저장소의 designers/{slug}.yaml 위에 이 칸들만 덮어쓴다(build.py merge_content — 같은 칸 · 비슷한 한도를 다시 본다).
 * 도메인 · 디자인 · 이름은 여기서 바꾸지 않는다. 사진(프로필 · 작업)은 site-photos 버킷(0031)의 경로만 담는다 — 배포가 받아
 * 손님 페이지 안에 싣는다. 영어판은 같은 칸을 따로 고치고, 한국어를 고친 칸은 '영어도 확인'
 * (en_check)으로 남긴다 — 영어 칸을 고치거나 '확인했어요'를 누르면 빠진다.
 */
export type Spec = { name: string; desc: string; signature?: boolean };
export type Faq = { q: string; a: string };
export type Lang = {
  tagline: string;
  specialties: Spec[];
  about: string[];
  faq: Faq[];
  location: { address: string; directions: string };
};
/** 작업 사진 — 버킷 경로 · 한 줄(시술 이름 등). 영어판엔 caption_en(없으면 한국어 그대로). */
export type Photo = { img: string; caption: string; caption_en?: string };
export type SiteContent = Lang & {
  booking_url: string;
  instagram: string;
  /** 올린 프로필 사진(버킷 경로). 비면 저장소에 있던 사진 그대로 */
  photo?: string;
  photos?: Photo[];
  en?: Lang;
  en_check?: EnKey[];
};

export const PHOTO_BUCKET = 'site-photos';
export const PHOTOS_MAX = 9;
/** {매장 slug}/{무작위 이름}.jpg — 앱 서버(/api/site/photo)가 붙이는 모양 그대로만 받는다(다른 경로 · 다른 곳 금지). */
export const PHOTO_PATH = /^[a-z0-9_-]{1,40}\/[0-9a-f-]{36}\.(jpg|webp|png)$/;
export const photoUrl = (base: string, path: string): string =>
  `${base.replace(/\/$/, '')}/storage/v1/object/public/${PHOTO_BUCKET}/${path}`;
/** 내용이 쓰는 사진 경로 전부 — 저장할 때 안 쓰게 된 사진을 지우는 데 쓴다. */
export const photoPaths = (c: Partial<SiteContent> | null | undefined): string[] =>
  [c?.photo || '', ...(c?.photos ?? []).map((p) => p.img)].filter((x) => PHOTO_PATH.test(x));

/** 영어도 확인할 수 있는 칸(한국어 칸과 짝). */
export const EN_KEYS = ['tagline', 'specialties', 'about', 'faq', 'location'] as const;
export type EnKey = (typeof EN_KEYS)[number];
export const EN_KEY_WORD: Record<EnKey, string> = {
  tagline: '소개 문구', specialties: '시술', about: '소개 글', faq: '자주 묻는 질문', location: '주소 · 찾아오시는 길',
};

export const LIMIT = {
  tagline: 300, specName: 40, specDesc: 500, specs: 10, about: 200, abouts: 8, faqQ: 150, faqA: 800, faqs: 15,
  address: 200, directions: 300, booking: 600, caption: 40, captionEn: 60,
} as const;

type Ok<T> = { ok: true; value: T };
type Bad = { ok: false; error: string };

const str = (v: unknown): string => (typeof v === 'string' ? v.trim() : '');
const arr = (v: unknown): unknown[] => (Array.isArray(v) ? v : []);

function cleanLang(raw: unknown, where: string): Ok<Lang> | Bad {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const tagline = str(r.tagline);
  if (!tagline) return { ok: false, error: `${where}소개 문구를 적어 주세요` };
  if (tagline.length > LIMIT.tagline) return { ok: false, error: `${where}소개 문구는 ${LIMIT.tagline}자까지예요` };

  const specialties: Spec[] = [];
  for (const s of arr(r.specialties)) {
    const o = (s && typeof s === 'object' ? s : {}) as Record<string, unknown>;
    const name = str(o.name);
    const desc = str(o.desc);
    if (!name && !desc) continue;                        // 빈 줄은 버린다
    if (!name) return { ok: false, error: `${where}시술 이름이 빈 줄이 있어요` };
    if (name.length > LIMIT.specName || desc.length > LIMIT.specDesc) {
      return { ok: false, error: `${where}시술은 이름 ${LIMIT.specName}자 · 설명 ${LIMIT.specDesc}자까지예요` };
    }
    specialties.push(o.signature === true ? { name, desc, signature: true } : { name, desc });
  }
  if (!specialties.length) return { ok: false, error: `${where}시술을 하나 이상 적어 주세요` };
  if (specialties.length > LIMIT.specs) return { ok: false, error: `${where}시술은 ${LIMIT.specs}개까지예요` };

  const about = arr(r.about).map(str).filter(Boolean);
  if (!about.length) return { ok: false, error: `${where}소개 글을 한 줄 이상 적어 주세요` };
  if (about.length > LIMIT.abouts || about.some((a) => a.length > LIMIT.about)) {
    return { ok: false, error: `${where}소개 글은 ${LIMIT.abouts}줄 · 줄마다 ${LIMIT.about}자까지예요` };
  }

  const faq: Faq[] = [];
  for (const f of arr(r.faq)) {
    const o = (f && typeof f === 'object' ? f : {}) as Record<string, unknown>;
    const q = str(o.q);
    const a = str(o.a);
    if (!q && !a) continue;
    if (!q || !a) return { ok: false, error: `${where}질문과 답을 함께 적어 주세요` };
    if (q.length > LIMIT.faqQ || a.length > LIMIT.faqA) {
      return { ok: false, error: `${where}질문은 ${LIMIT.faqQ}자 · 답은 ${LIMIT.faqA}자까지예요` };
    }
    faq.push({ q, a });
  }
  if (faq.length > LIMIT.faqs) return { ok: false, error: `${where}자주 묻는 질문은 ${LIMIT.faqs}개까지예요` };

  const loc = (r.location && typeof r.location === 'object' ? r.location : {}) as Record<string, unknown>;
  const address = str(loc.address);
  const directions = str(loc.directions);
  if (address.length > LIMIT.address || directions.length > LIMIT.directions) {
    return { ok: false, error: `${where}주소는 ${LIMIT.address}자 · 찾아오시는 길은 ${LIMIT.directions}자까지예요` };
  }
  return { ok: true, value: { tagline, specialties, about, faq, location: { address, directions } } };
}

/** 저장 전 검사 — 앞뒤 공백을 걷고 빈 줄은 버린다. 예약 링크는 https 만, 인스타는 계정 이름만(@ 없이). */
export function cleanContent(raw: unknown): Ok<SiteContent> | Bad {
  const r = (raw && typeof raw === 'object' ? raw : {}) as Record<string, unknown>;
  const ko = cleanLang(r, '');
  if ('error' in ko) return ko;   // 'in' 으로 가른다 — 엄격 모드가 아닌 컴파일(테스트)에서도 좁혀진다
  const booking_url = str(r.booking_url);
  if (!/^https:\/\/[^\s"'<>]+$/.test(booking_url) || booking_url.length > LIMIT.booking) {
    return { ok: false, error: '예약 링크는 https:// 로 시작하는 주소여야 해요' };
  }
  const instagram = str(r.instagram).replace(/^@/, '');
  if (!/^[A-Za-z0-9._]{1,30}$/.test(instagram)) return { ok: false, error: '인스타는 계정 이름만 적어 주세요(예: hayewoni)' };
  const out: SiteContent = { ...ko.value, booking_url, instagram };
  const photo = str(r.photo);
  if (photo) {
    if (!PHOTO_PATH.test(photo)) return { ok: false, error: '프로필 사진을 다시 올려 주세요' };
    out.photo = photo;
  }
  const photos: Photo[] = [];
  for (const x of arr(r.photos)) {
    const o = (x && typeof x === 'object' ? x : {}) as Record<string, unknown>;
    const img = str(o.img);
    if (!PHOTO_PATH.test(img)) return { ok: false, error: '작업 사진 하나를 다시 올려 주세요' };
    const caption = str(o.caption);
    const caption_en = str(o.caption_en);
    if (caption.length > LIMIT.caption || caption_en.length > LIMIT.captionEn) {
      return { ok: false, error: `사진 설명은 ${LIMIT.caption}자(영어 ${LIMIT.captionEn}자)까지예요` };
    }
    photos.push(caption_en ? { img, caption, caption_en } : { img, caption });
  }
  if (photos.length > PHOTOS_MAX) return { ok: false, error: `작업 사진은 ${PHOTOS_MAX}장까지예요` };
  if (photos.length) out.photos = photos;
  if (r.en !== undefined && r.en !== null) {
    const en = cleanLang(r.en, '영어판 ');
    if ('error' in en) return en;
    out.en = en.value;
  }
  const check = arr(r.en_check).filter((k): k is EnKey => (EN_KEYS as readonly unknown[]).includes(k));
  if (out.en && check.length) out.en_check = [...new Set(check)];
  return { ok: true, value: out };
}

/** 한국어 칸을 고쳤으면 영어 칸도 확인 — 처음 내용과 견줘 바뀐 한국어 칸을 en_check 에 더한다. */
export function markEnCheck(before: SiteContent, after: SiteContent, prev: EnKey[] = []): EnKey[] {
  const changed = EN_KEYS.filter((k) => JSON.stringify(before[k]) !== JSON.stringify(after[k]));
  return [...new Set([...prev, ...changed])];
}
