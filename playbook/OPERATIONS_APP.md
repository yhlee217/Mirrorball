# 운영 안내서 — 디자이너 앱(살롱 컨시어지)

> 지금 앱 기준(2026-10-15, 개선 계획 v13 P2). v5~v12 계획서의 '운영자가 할 일'을 여기에 모았다 — 앞으로 새로 생기는 할 일도
> 여기에 더한다. 예전 소개 페이지 · 노출 진단 런북은 `playbook/OPERATIONS.md`.
> 키 값은 어디에도 붙여넣지 않는다(채팅 · 이슈 · 문서). 맥의 `web/.env.local` 에만 둔다.

## 0. 한눈에

| 무엇 | 어디서 | 메모 |
|---|---|---|
| 앱 | `web/` → Cloudflare Pages | 브랜치 `claude/charming-planck-hmgazi` 에 푸시되면 몇 분 뒤 배포 |
| 손님용 프로필 | GitHub Pages `deploy-github-pages`, 푸시마다 → https://hayewoni.com/ | 하예원 부원장 프로필(영어 `/en/`). 도메인은 가비아(2026-12-05 구입, 1년) — **자동 연장을 켜 둔다**(만료되면 페이지가 사라진다). 연결은 저장소 Settings → Pages → Custom domain(12.5 연결 확인 — www 는 맨 앞으로 넘어가고, https 인증서는 GitHub 이 알아서 갱신한다). 옛 github.io 주소는 새 도메인으로 넘어간다 |
| 손님 페이지 관리 | 앱 → 설정 → '손님 페이지 관리'(`/site`, `0030` 뒤) | 하예원님 계정 · 운영자 계정만(앱 로그인 + DB 권한). 공지(보이는 기간 안에만) · 휴무(설정의 휴가 기간, 쉬는 첫날 14일 전부터)가 hayewoni.com 소개 아래 카드로 바로 뜬다 — 다시 배포할 필요 없음. **페이지 내용**(소개 · 시술 · FAQ · 찾아오시는 길 · 예약 링크 · 프로필 사진 · 작업 사진 9장 — `0031` 뒤)도 손님 화면과 같은 모양에서 고친다 — 저장하면 GitHub `site-content-check`(10분마다 예약)가 알아서 배포한다. 다만 이 저장소의 GitHub 예약은 크게 밀려서(12.12 실측: 매일 감시가 14시간쯤 늦게 돈다) **늦으면 반나절** — 바로 하려면 배포 토큰(1~3분, §4 `0030` 2단계) |
| AI 비서 연결 | 앱 → 손님 페이지 관리 → 'AI 비서 연결'(`/api/mcp/{열쇠}`, `0032` 뒤) | 뮤즈 · Claude 같은 비서의 커넥터에 연결 주소를 붙이면 '휴무 넣어줘 · 공지 올려줘'를 말로. 공지 · 휴무만(손님 정보 · 통계 · 내용 · 사진 없음). 주소는 한 번만 보이고 DB 엔 해시만 — 새어 나가면 '끊기'. 매장당 다섯 개까지 |
| 데이터 | Supabase | 손님 이름 · 번호는 매장 키로 암호화(`pii_enc`) — 화면만 푼다 |
| 수집 | 매장 맥(국내 IP), 매주 일요일 14시 — **2026-11-23부터 쉼** | **운영자 결정으로 멈춤**(약관 리스크(`LAUNCH.md`) · 맥 운영 부담 — 맥에서 `launchctl unload` 로 일요일 수집 · 밀린 수집을 내림). 앱은 10.21까지 데이터로 열린다. HandSOS 엔 엑셀 내보내기가 없어 파일 올리기 길은 없다(§7 확인된 사실). 다시 켜려면 맥 `bash scripts/mac/install_schedule.sh collect` + 감시의 `COLLECT_PAUSED` 비우기 — **켜기 전에 맥 로그부터**(`~/Library/Logs/Mirrorball/collect.out.log`): 11.24 감시에서 10.21 뒤 수집 기록은 없는데 백업은 최근 8일 안에 돌았다 → 맥은 켜져 있었고 수집만 기록 없이 실패했을 수 있다. 켜 있을 땐 HandSOS → Supabase, 주 1회, 맥이 꺼져 있었으면 다음 로그인 때 밀린 수집(`worker/catchup.py`) |
| 백업 | 같은 맥, 수집 뒤 | 앱에만 있는 데이터(메모 · 노쇼 표시 · 연락 기록 등)를 암호화해 주 1회 — **수집과 함께 쉼**(11.23). 따로 돌리려면 맥에서 `.venv/bin/python worker/backup.py` |
| 매일 감시 | GitHub Actions `sync-health`, 매일 10시쯤(GitHub 사정으로 늦을 수 있다) | 수집 지연(일요일 수집이 빠지면 월요일부터 · 8일) · 백업 · 화면 오류 · DB 용량(400MB 넘음) · 손님용 프로필(hayewoni.com 이 안 열림 · 인증서나 도메인 만료 14일 안 — 30일 안이면 알림만)은 실패(메일), 화면 속도 · 매장별 사용은 출력만. **수집 쉼(`COLLECT_PAUSED`) 동안엔 수집 · 백업 지연은 알림만**(11.23~) |
| DB 깨어 있게 | GitHub Actions `keepalive`, 매달 1일 · 15일 | 예약 워크플로(매일 감시 · 취약점 점검 · 이것)를 다시 켠다(v17 P1) — GitHub 은 공개 저장소에 60일 활동이 없으면 예약을 끄고, 감시가 꺼지면 Supabase 무료가 7일 뒤 멈춘다. 12.1 첫 실행 성공(세 워크플로 모두 켜짐). 켜기가 60일을 다시 세는지는 2027-01-10 확인. 꺼져 있으면 GitHub → Actions → 해당 워크플로 → Enable workflow |
| 손님 페이지 자동 반영 | GitHub Actions `site-content-check`, 10분마다 | 앱에서 고친 글 · 사진, 공지 · 휴무가 hayewoni.com 본문에 아직 안 나갔으면(DB ↔ content.json · notice.json) 배포를 돌린다 — 공지 · 휴무도 본문 · `llms.txt` · 구조화 데이터에 실려 AI 비서(뮤즈 등) · 검색이 읽는다. 배포 중 · 방금 배포 · 6시간 안 실패면 건너뛴다. keepalive 가 함께 켠다 |
| 자동 검증 | GitHub Actions `test`, 푸시마다 | 타입 검사 + 테스트. 빨갛게 끝나면 메일 |
| 취약점 점검 | GitHub Actions `deps-audit`, 매주 월요일 10시 30분 | 운영 의존성에 받아들이지 않은 높음 · 심각이 있으면 메일(`scripts/deps_audit.py`) |
| 열쇠 한 부 | 운영자 비밀번호 관리자 | `MIRRORBALL_KEK` — 맥 밖에서 다시 읽을 수 있는 유일한 사본(Cloudflare · GitHub 는 넣기만 된다). 맥이 없어져도 이것으로 되살린다(§6) |

## 1. 매주 흐름

| 언제 | 무엇이 일어나나 | 운영자가 볼 것 |
|---|---|---|
| 일요일 14시 | 맥이 수집 + 백업 | 월요일 감시가 초록인지(메일이 없으면 초록) |
| 월요일 | 챙길 고객 '이번 주 새로'가 바뀐다 | 운영 숫자(`/ops`) — 매장별 디자이너 화면 · 연락 수 |
| 매일 | 감시 | 메일이 오면 §6 |

## 2. 새 디자이너 연결

1. 매장이 아직 없으면(새 디자이너) — `secrets/stores.yaml` 의 designers 에 넣고 맥에서:

```bash
cd ~/Dev/Mirrorball && CONFIRM=1 .venv/bin/python worker/onboard_designers.py
```

2. 디자이너님께 **앱 주소 끝에 `/start`** 를 붙인 주소를 보낸다 — 홈 화면에 추가 → 그 앱에서 로그인(로그인 없이 열리는 안내 페이지).
   - **메일로 코드가 안 오면**(스팸함에도 없으면) 아래 3 대신 '코드가 메일로 안 올 때'로 간다. 메일 설정(SMTP)을 따로 하지
     않았다면 Supabase 기본 메일은 프로젝트 팀원 주소로만 가서, 처음엔 대개 이쪽이다(v15).
3. 디자이너님 화면에 '아직 매장에 연결되지 않았어요'와 이메일이 뜬다 — 그 이메일을 받는다.
4. 맥에서 미리보기 → 확인되면 연결(이메일 · 매장 이름은 그대로 바꿔 넣는다):

```bash
cd ~/Dev/Mirrorball && .venv/bin/python worker/link_designer.py 이메일 매장
```

```bash
cd ~/Dev/Mirrorball && CONFIRM=1 .venv/bin/python worker/link_designer.py 이메일 매장
```

5. 디자이너님이 앱에서 **다시 확인**을 누르면 자기 매장이 열린다.

**코드가 메일로 안 올 때** — 디자이너님 이메일을 전화나 카톡으로 받아, 맥에서 미리보기 → 확인되면 실행. 계정이 없으면
만들고, 매장에 잇고, 6자리 로그인 코드를 화면에만 찍는다(메일은 보내지 않는다):

```bash
cd ~/Dev/Mirrorball && .venv/bin/python worker/login_code.py 이메일 매장
```

```bash
cd ~/Dev/Mirrorball && CONFIRM=1 .venv/bin/python worker/login_code.py 이메일 매장
```

- 나온 코드를 불러 드린다 → 디자이너님은 앱 로그인 화면에서 이메일 → **코드를 이미 받았다면 입력하기** → 코드. 매장이
  이미 이어져 있어 바로 자기 매장이 열린다('다시 확인' 단계가 없다).
- 코드는 한 번만 · 1시간 안에. 새로 만들면 앞의 코드는 못 쓴다. 나중에 로그인이 풀렸을 때도 같은 명령이다(이미 이어진
  계정이면 코드만 나온다 — 매장 이름은 빼도 된다).
- 메일로도 코드가 가게 하려면(선택): 메일 설정(SMTP) + 메일 양식 두 개 — `supabase/email_templates/README.md`.

- 누가 어느 매장에 이어져 있나(이메일은 가려서):

```bash
cd ~/Dev/Mirrorball && .venv/bin/python worker/link_designer.py --list
```

- 기다리다 '데모로 둘러보기'를 눌렀던 계정도, 실제 매장을 이으면 실제 매장이 먼저 열린다.
- 이미 다른 실제 매장에 이어진 계정은 막힌다 — 정말 둘 다 이을 때만 앞에 `MULTI=1`.

## 3. 운영자 폰 · 운영 숫자

- **운영자 폰 표시**: 운영자 폰(PC 로도 보면 거기서도)에서 앱 주소 끝에 `/settings?op=1` 을 붙여 한 번 연다('이 폰은 운영자 폰' 알림). 풀 때는 `?op=0`.
  - 그 폰에서 연 화면은 디자이너 사용 수에서 빠진다(화면 속도엔 남는다).
  - 설정 맨 아래에 **운영 숫자** 버튼이 생긴다(디자이너 화면엔 없다). `0027` 뒤엔 운영자 계정(§4 `ops_add_reader`)일 때만.
- **운영 숫자(`/ops`)**: 매장별 디자이너 화면 수 · 앱으로 연 비율 · 연락한 손님 수 · 마지막 사용 · 운영자 폰 화면 수, 화면별 속도(지난 7일). 매일 감시와 같은 숫자다. 손님 정보는 없다.
  - `0027` 전엔 운영자 폰 표시(쿠키)로 열린다 — 누구나 켤 수 있는 표시라, `0027` 뒤엔 **운영자 계정**으로 로그인했을 때만 열린다.
- **디자이너님이 직접 고르는 것**: 설정 → 연락 버튼(💬 문자 / 📤 카톡 등), 휴무.

## 4. SQL(마이그레이션) 이력

Supabase → SQL Editor 에서 `supabase/migrations/` 파일을 번호 순서대로 실행한다. 모두 다시 돌려도 안전하게 만들어져 있다.

| 파일 | 무엇 | 실행 |
|---|---|---|
| `0001` ~ `0021` | 기본 표 · 보안(RLS) · 손님 · 거래 · 예약 · 성별 등 | 실행됨(앱이 돌고 있다) |
| `0022_sync_health.sql` | 수집 감시 함수 | 실행됨(매일 감시가 쓴다) |
| `0023_ops_events.sql` | 백업 · 화면 오류 기록 | 실행됨 |
| `0024_speed_usage.sql` | 화면 속도 · 매장별 사용 · 매장 통계 저장 | 실행됨(2026-10-15) |
| `0025_usage_designer.sql` | 사용 수는 디자이너 것만 · 기록 시작 | 실행됨(매일 감시에 '화면 기록 10.15 16:58부터'가 찍힘 — 10.19 확인) |
| `0026_csp_reports.sql` | 보안 정책(CSP) 어긋남 기록 — 한 주 '보고만' 동안, v16 P3(10.26)부터는 막힌 것 | 실행됨(매일 감시에 '어긋남 없음'이 찍힘 — 10.19 확인) |
| `0027_ops_lock.sql` | 운영 숫자 문단속 — 공개 키로는 안 보이게(운영자 계정 · 감시 열쇠만) | 실행됨(10.26 — 감시 열쇠 · 운영자 계정까지, 10.27 감시로 확인) |
| `0028_db_size.sql` | DB 용량 — 무료 한도(500MB) 다가가면 알림(400MB) | 실행됨(10.26 — 감시에 '전체 30MB / 무료 500MB') |
| `0029_care_open_server.sql` | 챙길 고객 펼침 수 · 앱 첫 열기 서버 시간(숫자만, 손님 없음) | 실행됨(10.26 — 감시 매장 줄에 '챙길 고객 펼침') |
| `0030_site_pages.sql` | 손님 페이지 관리 — 공지 · 휴무 안내 · 고친 내용(v18). 하예원님 손님 페이지(hayewoni.com) 한 줄 | 실행됨(12.5 — hayewoni.com 이 공지 · 휴무를 읽어 감, 공개 키로 표를 직접 읽거나 쓰는 건 막힘을 확인). 설정 맨 위에 '손님 페이지 관리' |
| `0031_site_photos.sql` | 손님 페이지 사진 — 프로필 · 작업 사진 저장소(`site-photos` 공개 버킷, 한 장 3MB · JPEG/WebP/PNG, 쓰기는 앱 서버만) | **실행 전** — 실행해야 '내용 고치기'에서 사진이 올라간다 |
| `0032_site_connectors.sql` | AI 비서 연결(MCP) 열쇠 — 해시만 담는다. 비서(뮤즈 · Claude 등)는 공지 · 휴무만 다룬다 | **실행 전** — 실행해야 손님 페이지 관리의 'AI 비서 연결'이 열린다 |

새 SQL 이 생기면 이 표에 한 줄 더한다.

**`0030` 손님 페이지 관리 — 두 단계**(개선 계획 v18)

1. `0030_site_pages.sql` 실행 → 앱 설정 맨 위에 '손님 페이지 관리'가 생긴다(하예원님 계정 · 운영자 계정에만). 공지 · 휴무는
   이것만으로 바로 hayewoni.com 에 뜬다.
2. (선택 — 토큰이 없어도 `site-content-check` 가 10~30분 안에 알아서 반영한다. 1~3분으로 당기려면) **배포 토큰** — 앱이 저장할 때 GitHub 배포를 한 번 돌리게 하는 열쇠. 이 저장소의 작업(배포 등)을
   돌리고 멈추는 것만 되고 코드는 못 바꾼다. 없어도 저장은 되고, 다음 배포(저장소가 바뀔 때) 반영된다.
   - GitHub → 오른쪽 위 프로필 사진 → Settings → Developer settings → Personal access tokens → **Fine-grained tokens** → Generate new
     token. 이름 `mirrorball 배포`, 만료 1년(캘린더에 '토큰 다시 만들기'를 적어 둔다), Repository access → Only select repositories →
     `yhlee217/Mirrorball`, Permissions → Repository permissions → **Actions: Read and write** 만(나머지는 그대로) → Generate token.
   - 나온 값을 Cloudflare → Workers & Pages → 앱 프로젝트 → Settings → 환경 변수(Variables and Secrets) → 추가, 종류 **Secret**,
     이름 `GITHUB_DEPLOY_TOKEN`, Production 에 저장. Cloudflare 는 새 배포부터 값을 읽는다 — Deployments → 맨 위 배포 → Retry
     deployment(또는 다음 푸시). 값은 채팅 · 문서 · 이슈 어디에도 붙여 넣지 않는다.
   - 확인: 앱 → 손님 페이지 → 내용 고치기 → 저장하면 '1~3분 뒤 hayewoni.com 에 반영돼요'가 뜨고, GitHub → Actions →
     deploy-github-pages 에 새 실행이 생긴다.

**`0027` · `0028` · `0029` 세 단계** — 0025 · 0026 을 먼저 실행한 뒤, 같은 SQL Editor 에서 이어서 한다. 하나라도 빠지면 매일 감시가 빨갛게
끝나거나 운영 숫자 화면이 안 열린다(조용히 넘어가지 않게 했다).

1. `0027_ops_lock.sql` → `0028_db_size.sql` → `0029_care_open_server.sql` 차례로 실행
2. 감시 열쇠 만들기 — 아래 한 줄이 열쇠를 **한 번만** 보여 준다(DB 엔 해시만 남는다). 그 값을 GitHub → 저장소 → Settings →
   Secrets and variables → Actions → **New repository secret**, 이름 `OPS_WATCH_KEY` 에 붙여 넣는다. 서비스 키가 아니라 운영
   숫자만 여는 열쇠다. 채팅 · 문서엔 붙여 넣지 않는다. 다시 만들면 앞의 열쇠는 못 쓴다(GitHub 값도 새로).

```sql
select public.ops_new_watch_key();
```

3. 운영자 계정 — 운영자님이 앱에 로그인하는 이메일로(따옴표 안만 바꾼다):

```sql
select public.ops_add_reader('운영자 이메일');
```

- 확인: 다음 매일 감시가 초록이고, 운영자 폰에서 설정 → 운영 숫자가 열리면 끝. 다른 계정에선 운영 숫자 버튼이 사라진다.

## 5. 맥에서 할 일

- **코드 받기** — 맥 쪽 기능(백업 · 연결 스크립트 · 사용 현황)이 바뀌었을 때. **2026-10-18 일요일 14시 수집 전에 한 번 꼭**(첫 백업 — 안 하면 10.20부터 감시가 '백업 없음'으로 실패한다):

```bash
cd ~/Dev/Mirrorball && git pull origin claude/charming-planck-hmgazi
```

- **사용 현황**(매장별 계정 수 · 마지막 로그인 · 연락 수 — 이름 · 이메일 없음):

```bash
cd ~/Dev/Mirrorball && .venv/bin/python worker/usage_probe.py
```

- 수집은 launchd(`com.mirrorball.collect`)가 일요일에 돌린다 — 손댈 것 없음. 확인은 `DEPLOY.md` 의 `launchctl list | grep mirrorball`.
- **밀린 수집**(2026-10-21) — 일요일 14시에 맥이 꺼져 있으면 그 주 수집이 빠진다(잠자기는 깨어난 뒤 돈다). 그래서 로그인할 때
  `com.mirrorball.catchup` 이 마지막 성공을 보고 지난 일요일 14시 뒤로 성공이 없으면 평소 수집(백업까지)을 한 번 돌린다 — 밀린
  주만이라 주 1회 그대로, 실패하면 하루 한 번까지만, 일요일 수집 2시간 전부터는 그쪽에 맡긴다(10.22 — 주중에 수동 수집을 한
  다음 주도 놓치지 않게 '7일 넘었나'에서 바꿈). 코드를 받은 뒤 **한 번** 다시 등록한다(일요일 수집과 함께 깔린다):

```bash
cd ~/Dev/Mirrorball && bash scripts/mac/install_schedule.sh collect
```

  등록하는 순간에도 한 번 판단한다 — 로그(`~/Library/Logs/Mirrorball/collect.out.log`)에 `[catchup]` 줄이 보이면 걸린 것이다.
- **열쇠 한 부**(한 번, v15) — `web/.env.local` 의 `MIRRORBALL_KEK` 값을 비밀번호 관리자(아이폰 '암호' 앱 · 1Password 등)에
  한 부 둔다. 채팅 · 문서 · 메신저엔 붙여 넣지 않는다. 그다음 맞게 적었는지 — 매장마다 '매장 열쇠 풀림', 비밀번호 관리자
  값을 붙여 넣으면 '같아요'(값은 화면에 안 보이고 어디에도 찍히지 않는다):

```bash
cd ~/Dev/Mirrorball && .venv/bin/python worker/kek_check.py
```

  열쇠를 바꾸면(`playbook/KEY_ROTATION.md`) 비밀번호 관리자 값도 새 열쇠로 바꾸고 다시 확인한다.

## 6. 문제가 생기면

| 증상 | 먼저 볼 곳 | 할 일 |
|---|---|---|
| 감시 메일 — 수집 지연(일요일 수집 없음 · 8일 넘음) | 감시 기록의 '10.25 일요일 수집 없음 — 시도 없음'(맥이 꺼져 있었다) · '— 마지막 시도 … 실패' · '그 뒤 시도 없음' | 꺼져 있었으면 맥을 켜고 로그인하면 밀린 수집이 돈다(§5 등록 뒤). 바로 돌리려면 수동 수집: `cd ~/Dev/Mirrorball && FORCE=1 bash worker/run_mac.sh` |
| 감시 메일 — 백업 없음 · 늦음 | 맥의 코드가 최신인가(§5 코드 받기) | 코드를 받고 다음 일요일을 기다리거나, 수동 수집(백업이 따라 돈다) |
| 감시 메일 — 화면 오류가 많음 | 운영 숫자 · 디자이너님께 어느 화면인지 | 화면 이름(경로)을 알려 주시면 고친다 — 오류 기록엔 손님 정보가 없다 |
| 자동 검증(`test`) 메일 — 빨강 | GitHub → Actions → test | 그대로 알려 주시면 고친다(배포된 앱은 그 전 상태로 돈다) |
| 취약점 점검(`deps-audit`) 메일 — 빨강 | GitHub → Actions → deps-audit 의 '받아들이지 않은' 줄 | 그대로 알려 주시면 의존성을 올린다 |
| 감시 메일 — DB 용량 경고(400MB 넘음) | 감시 기록 · 운영 숫자 'DB 용량'의 큰 표 | 500MB 를 넘으면 무료 프로젝트는 읽기 전용이 되어 앱 저장 · 수집이 막힌다. 큰 표를 그대로 알려 주시면 정리할 SQL 을 드린다(화면 기록 `ops_events` 의 오래된 줄 등). 손님 · 거래 표가 크면 Pro(8GB)로 올릴지 정한다 |
| 손님 페이지 배포 빨강(`deploy-github-pages` — '고친 내용을 못 읽었다' · '모양이 틀렸다') | GitHub → Actions → deploy-github-pages 기록 | 지난 페이지는 그대로 떠 있다(고친 내용이 예전 내용으로 되돌아가지 않게 배포를 멈춘 것). DB 가 멈췄으면 Supabase 대시보드에서 다시 켜고, 내용이 깨졌으면 앱 → 내용 고치기에서 다시 저장 → 저장소 Actions 에서 Re-run |
| 감시 메일 — 손님용 프로필(hayewoni.com) | 감시 기록의 '손님용 프로필' 줄 — 안 열림 · 인증서 · 도메인 만료 중 무엇인지 | 도메인 만료: 가비아에서 연장(자동 연장 결제 카드 확인). 안 열림: 가비아 DNS 관리툴의 A 넷 · www CNAME 과 저장소 Settings → Pages 의 도메인 · DNS check. 인증서: Settings → Pages 에서 도메인을 지웠다 다시 저장(GitHub 이 새로 받는다) |
| 감시 메일 — '감시 열쇠' 조회 실패(HTTP 401) | GitHub 비밀값 `OPS_WATCH_KEY` | §4 `0027` 2단계 — 열쇠를 다시 만들어 GitHub 값을 바꾼다 |
| 손님 이름이 '고객'으로만 보임 | 매장 키(`dek_wrapped`) · 맥 `.env.local` 의 KEK | `playbook/KEY_ROTATION.md` |
| 데이터를 되살려야 함 | 백업 파일 | 미리보기 `.venv/bin/python worker/backup.py --restore 파일` → 확인 뒤 `--apply` |
| 맥이 고장 나거나 없어짐 | 비밀번호 관리자의 열쇠 한 부 | 아래 '맥이 없어지면' 순서. 앱은 Cloudflare 에 있는 열쇠로 그대로 돈다 |

### 맥이 없어지면

앱 · 매일 감시는 그대로 돈다. 멈추는 것은 일요일 수집 · 백업뿐이다. 손님 데이터의 원본은 DB 이고, HandSOS 접속 정보 ·
매장 열쇠는 열쇠(KEK)로 감싸서 DB 에 있다 — 그래서 열쇠 한 부만 있으면 새 맥에서 모두 되살아난다.

1. 새 맥에 저장소를 받고 파이썬 환경을 만든다:

```bash
mkdir -p ~/Dev && cd ~/Dev && git clone https://github.com/yhlee217/Mirrorball.git
```

```bash
cd ~/Dev/Mirrorball && python3 -m venv .venv && .venv/bin/pip install -r worker/requirements.txt && .venv/bin/python -m playwright install chromium
```

2. `web/.env.local` 을 채운다 — Supabase 주소 · 공개 키 · 서비스 키는 Supabase 대시보드(설정 → API)에서, `MIRRORBALL_KEK` 는
   비밀번호 관리자에서. 키 값은 그 파일에만 넣는다.
3. 열쇠가 맞는지(§5 `kek_check.py`) → 수집 한 번(`FORCE=1 bash worker/run_mac.sh`) → 일요일 자동 실행 다시 걸기
   (`bash scripts/mac/install_schedule.sh collect`, `DEPLOY.md` A-2).
4. 백업은 다음 일요일부터 다시 쌓인다. Cloudflare · GitHub 는 손대지 않는다.

## 7. 남은 운영자 확인(계획서에서 이어짐)

> 운영자가 이미 답한 것은 아래 '확인된 사실'로 옮기고 다시 묻지 않는다. 새 계획서는 이 목록만 이어 받는다.

- **열쇠 한 부**(v15 P1) — 비밀번호 관리자에 `MIRRORBALL_KEK` → 맥에서 `kek_check.py`(§5)
- 하예원 디자이너님께 **세 가지**(v16 P1 — 연락 0명) — 챙길 고객을 보고 연락해 본 적 · 주로 쓰는 연락 수단(문자 / 카톡 / 전화) · '보내기'가 어디 있으면 누를지. 문구는 `playbook/IMPROVE_PLAN_v16.md` §5
- 키 교체 · 개인정보 처리방침 초안(v5)

### 확인된 사실 — 다시 묻지 않는다

- **HandSOS 엔 엑셀 내보내기가 없다**(예약 · 매출 · 고객 모두) — HandSOS 가 일부러 막아 둔 것으로 보인다. 운영자가 여러 번
  알려 줬는데 계획서에 적지 않아 v6 · v8 · v10~v16 에서 같은 질문이 되풀이됐다(2026-11-24 기록). 그래서 '매장이 내보낸 파일
  올리기'는 길이 없다. HandSOS 의 서면 승낙도 어려울 것으로 본다(운영자 판단, 11.24).
- **HandSOS 고객 화면엔 생일 칸이 없다**(11.24 운영자 확인) — 생일 안부는 HandSOS 에서 받을 수 없다. 하려면 앱에서
  디자이너가 직접 넣는 칸이 있어야 한다.
- **SQL 0027 · 0028 · 0029 · 감시 열쇠 · 운영자 계정** — 10.26 에 끝(10.27 감시로 확인).
- **수집 쉼** — 11.23 운영자가 맥 수집을 내렸다(`LAUNCH.md` · 한눈에 '수집').
