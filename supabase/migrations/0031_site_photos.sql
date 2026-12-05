-- 0031: 손님 페이지 사진 — 프로필 사진 · 작업 사진(개선 계획 v18, 12.5 운영자 요청 '왜 사진 등록은 못 해?').
--
-- 담는 곳
--   site-photos 공개 버킷 — 앱 '내용 고치기'에서 고른 사진(폰에서 긴 쪽 1600px JPEG 로 줄이고 위치 정보 같은 사진 속 정보는
--   지운 뒤)만 담는다. 경로는 {매장 slug}/{무작위 이름}.jpg. 배포(build.py)가 공개 주소로 받아 hayewoni.com 안(/img/)에 싣는다
--   — 손님 페이지는 이 버킷에 기대지 않는다.
--
-- 문(권한)
--   읽기: 공개(손님 페이지에 그대로 나가는 사진). 올리기 · 지우기: 앱 서버만 — 로그인 + 그 매장의 손님 페이지가 보이는 계정
--   (0030 RLS)인지 확인한 뒤 서버 키로 한다(/api/site/photo). 그래서 storage.objects 에 공개 키 · 로그인 계정용 쓰기 정책은
--   두지 않는다. 한 장 3MB · JPEG/WebP/PNG 만.
--   손님 얼굴이 나온 사진은 그 손님이 동의한 것만 — 앱 화면에 안내가 있다.
--
-- 실행 순서 — 0030 다음. 다시 돌려도 안전하다(on conflict).

insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('site-photos', 'site-photos', true, 3145728, array['image/jpeg', 'image/webp', 'image/png'])
on conflict (id) do update
  set public = true,
      file_size_limit = excluded.file_size_limit,
      allowed_mime_types = excluded.allowed_mime_types;
