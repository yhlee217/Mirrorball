/**
 * 손님 페이지 사진을 올리기 전에 폰에서 줄인다(개선 계획 v18 — 프로필 · 작업 사진).
 *
 * 폰 사진은 3~10MB 라 그대로 올리면 느리고 저장소(무료 1GB)를 빨리 쓴다. 긴 쪽 1600px JPEG(품질 0.82, 보통 200~400KB)로
 * 다시 그린다 — 다시 그리면 사진 속 정보(찍은 위치 · 기기)도 빠진다. 사진 방향(세로로 찍은 것)은 브라우저가 맞춰 그린다.
 * 화면(브라우저)에서만 쓴다.
 */
export const SHRINK_MAX = 1600;
export const SHRINK_QUALITY = 0.82;

export async function shrinkPhoto(file: Blob, max = SHRINK_MAX, quality = SHRINK_QUALITY): Promise<Blob> {
  const url = URL.createObjectURL(file);
  try {
    const img = await new Promise<HTMLImageElement>((ok, bad) => {
      const i = new Image();
      i.onload = () => ok(i);
      i.onerror = () => bad(new Error('사진을 열지 못했어요'));
      i.src = url;
    });
    const scale = Math.min(1, max / Math.max(img.naturalWidth, img.naturalHeight));
    const w = Math.max(1, Math.round(img.naturalWidth * scale));
    const h = Math.max(1, Math.round(img.naturalHeight * scale));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) throw new Error('사진을 줄이지 못했어요');
    ctx.drawImage(img, 0, 0, w, h);
    return await new Promise<Blob>((ok, bad) =>
      canvas.toBlob((b) => (b ? ok(b) : bad(new Error('사진을 줄이지 못했어요'))), 'image/jpeg', quality));
  } finally {
    URL.revokeObjectURL(url);
  }
}
