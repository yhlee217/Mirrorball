"""수집이 멈췄는지 맥 밖에서 확인한다 — GitHub Actions 가 매일 실행.

왜 맥 밖인가
    수집이 조용히 멈춘 걸 두 번 당했고, 두 번 다 '맥 안에서만 보이는 신호'였다.
      2026-08     프리플라이트가 runs/collect.out.log 에만 외쳤다
      2026-09~10  크로미움이 사라져 일요일 5번이 전부 죽었다 → 5주치 공백
    맥이 꺼져 있어도, 크로미움이 없어도, 알림을 놓쳐도 걸리는 감시자가 필요하다.

곁따라오는 효과
    Supabase 무료 플랜은 API 요청이 일정 기간 없으면 프로젝트를 일시정지한다.
    주 1회 수집은 그 기준과 간격이 거의 같아 여유가 없다 — 이 일일 호출이
    그 타이머를 매일 리셋한다.

권한
    sync_jobs 를 직접 읽지 않고 0022_sync_health.sql 의 security definer 함수만
    호출한다. 그래서 anon 키로 충분하고(이미 웹 번들에 공개된 키), 고객 정보에는
    닿을 수 없다.

종료 코드
    0  정상
    1  수집 지연 — Actions 실행이 실패로 뜨고 저장소 소유자에게 메일이 간다

지연 판정(개선 계획 v16 P0, 2026-10-26)
    · 판정할 일요일 수집 차례(일 14:00 KST — 그 뒤 20시간, 월 10시부터 판정) 뒤로 성공이 없으면 그 주를 놓친 것이다.
      밀린 수집(worker/catchup.py)과 같은 판정이다. '마지막 성공 8일'로만 보면 주중에 수동 수집을 한 주는 일요일이
      빠져도 열흘 가까이 몰랐다(10.21 수 수동 수집 → 10.25 일 빠짐 → 10.30 에야 실패).
    · 마지막 성공 8일(STALE_DAYS)은 바깥 테두리로 그대로 둔다 — 앱(web/lib/sync.ts isSyncStale)과 같은 기준.

수집 쉼(COLLECT_PAUSED, 2026-11-23 운영자 결정 — 약관 · 운영 부담으로 맥 수집을 멈춤)
    · 날짜를 넣으면 수집 지연을 실패로 치지 않는다 — 날마다 오던 실패 메일을 멈춘다. 매장 줄은 그대로 찍는다.
    · 주 1회 백업도 맥 수집에 붙어 함께 멈추므로 백업이 오래돼도 경고만 한다. 화면 오류 · DB 용량은 그대로 실패.
    · 다시 켜면(맥 install_schedule.sh collect) 이 값을 비운다.

운영 기록(0023 ops_health, 개선 계획 v5) — 같은 길로 함께 본다
    · 앱 데이터 백업(worker/backup.py, 맥 일요일) — 매장별 마지막 백업이 8일 넘으면 실패
    · 화면 오류(app/error.tsx 가 기록) — 지난 24시간 매장별 ERROR_LIMIT 건 이상이면 실패
    BACKUP_REQUIRED_SINCE 전에는 0023 미적용·백업 기록 없음을 경고만 한다(맥에 새 코드가 깔리고 첫
    일요일이 지나기 전) — 그 뒤로는 실패다. 안 그러면 '설치를 안 했다'를 영원히 모른다.

화면 속도 · 매장별 사용(0024 ops_speed · ops_usage, 개선 계획 v7) — 출력만 하고 실패로 만들지 않는다
    · 화면별 보통 · 느린 때(지난 7일, 폰에서 잰 '누른 순간 → 내용이 뜬 순간')
    · 매장별 화면 연 수 · 연락한 손님 수 · 마지막 사용 — 다음 개선을 정하는 숫자(맥 점검 없이)
    · 0025 뒤(개선 계획 v10 P0): 화면 수는 디자이너 것만(운영자 폰은 따로) · 그중 홈 화면 앱으로 연 비율 · 기록 시작
    · 0026 뒤(개선 계획 v14 P0): CSP 어긋남 — 규칙 · 출처별 건수(출력만). v16 P3 부터 정책이 막으니 '막힌 것'이다

손님용 프로필 도메인(PROFILE_URL, 2026-12-05 hayewoni.com — 가비아) — 손님에게 프로필이 열리는지
    · 손님처럼 https 로 열어 og:url 이 그 주소인지 본다(도메인이 만료되면 등록 업체 안내 페이지가 뜰 수 있다) — 아니면 실패.
      이름 풀이 · 연결이 흔들린 것일 수 있어 한 번 더 열어 본다
    · https 인증서 — GitHub 이 만료 30일쯤 전에 새로 받는다. 14일 남으면 갱신이 막힌 것이라 실패
    · 도메인 만료(RDAP — 공개 · 키 없음) — DOMAIN_WARN_DAYS(30) 남으면 알림, DOMAIN_FAIL_DAYS(14) 남으면 실패(자동 연장이 안 돈 것)
    · 인증서 날짜 · 만료일을 못 읽으면 알림만(조회처 사정) — 페이지가 열리는지가 먼저다

0027 뒤(개선 계획 v15 P2) — 운영 숫자 함수는 공개 키만으로는 거절한다. 감시 열쇠(OPS_WATCH_KEY)를 본문에 넣는다.

DB 용량(0028 ops_db_size, 2026-10-17) — 무료 플랜은 500MB 를 넘으면 읽기 전용(쓰기가 모두 막힘)이라, DB_WARN_MB(기본
400MB)를 넘으면 실패로 알린다. 0028 전이면 한 줄만 쓰고 실패로 만들지 않는다.

사용:
    SUPABASE_URL=... SUPABASE_ANON_KEY=... python3 scripts/sync_health_check.py
    STALE_DAYS=8    지연 판정 기준(기본 8)
    SLOT_GRACE_HOURS=20   일요일 수집 차례 뒤 판정까지 기다리는 시간(기본 20 — 월 10시)
    COLLECT_PAUSED=YYYY-MM-DD   수집을 멈춘 날 — 있으면 수집 지연 · 백업 지연은 실패가 아니라 알림만
    BACKUP_DAYS=8   백업 지연 기준(기본 8)
    ERROR_LIMIT=5   매장별 24시간 화면 오류 기준(기본 5)
    BACKUP_REQUIRED_SINCE=YYYY-MM-DD   이 날부터 백업 기록이 없으면 실패
    ALERT_WEBHOOK   (선택) 설정하면 지연 시 JSON 을 POST 한다
    OPS_WATCH_KEY   (0027 뒤 필수) 감시 열쇠 — SQL `select ops_new_watch_key();` 가 한 번 보여 준 값
    DB_LIMIT_MB=500 DB 용량 한도(무료 플랜) · DB_WARN_MB=400 이만큼 넘으면 실패
    PROFILE_URL=https://hayewoni.com/   (선택) 손님용 프로필 — 열림 · https 인증서 · 도메인 만료
    DOMAIN_WARN_DAYS=30 도메인 만료 알림 · DOMAIN_FAIL_DAYS=14 이만큼 남으면 실패
"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.request

# 수집은 일요일 1회다. 정상이면 '마지막 성공으로부터'는 최대 7일(일요일 수집 직전)이므로
# 8 이상은 예정된 일요일이 통째로 빈 것이다. web/lib/sync.ts 의 isSyncStale 과 같은 기준.
DEFAULT_STALE_DAYS = 8
# 일요일 수집 차례(일 14:00 KST) — 일요일 수집 plist · 밀린 수집(worker/catchup.py)과 같다(테스트가 본다).
SLOT_WEEKDAY = 6             # 일요일(파이썬 월=0)
SLOT_HOUR = 14
DEFAULT_SLOT_GRACE_HOURS = 20  # 차례 뒤 이만큼 지나서(월 10시)부터 판정 — 일요일 오후 감시가 수집을 기다리다 실패하지 않게
DEFAULT_BACKUP_DAYS = 8      # 백업도 일요일 1회 — 수집과 같은 이유로 8
DEFAULT_DB_LIMIT_MB = 500    # Supabase 무료 플랜 DB 한도 — 넘으면 읽기 전용(쓰기 25006)
DEFAULT_DB_WARN_MB = 400     # 80% — 넘으면 미리 알린다
MB = 1048576
DEFAULT_ERROR_LIMIT = 5      # 디자이너 한 명이 하루에 오류 화면을 다섯 번 보면 쓰기 어렵다
TIMEOUT = 30
# 손님용 프로필 도메인(2026-12-05 hayewoni.com) — 워크플로 PROFILE_URL. 비어 있으면 보지 않는다.
DEFAULT_DOMAIN_WARN_DAYS = 30  # 도메인 만료까지 이만큼 남으면 알림(출력만)
DEFAULT_DOMAIN_FAIL_DAYS = 14  # 이만큼 남으면 실패(메일) — 가비아 자동 연장이 아직 안 돈 것
CERT_FAIL_DAYS = 14            # GitHub 은 Let's Encrypt 인증서(90일)를 만료 30일쯤 전에 새로 받는다 — 14일이면 갱신이 막힌 것
_OG_URL_RE = re.compile(r'<meta property="og:url" content="([^"]*)"')


def evaluate(rows: list[dict], stale_days: float, now: dt.datetime | None = None,
             grace_hours: float = DEFAULT_SLOT_GRACE_HOURS) -> list[dict]:
    """지연된 테넌트만 돌려준다. 네트워크와 분리해 두어 테스트가 가능하다.

    판정할 일요일 수집 차례 뒤로 성공이 없거나(missed), 마지막 성공이 stale_days 넘었으면 지연이다.
    days_since 가 None 인 경우(= 성공 기록이 한 번도 없음)도 지연으로 본다 —
    '아직 한 번도 안 됐다'를 조용히 넘기면 설치 직후 실패를 영원히 모른다.
    """
    slot = judged_slot(now or dt.datetime.now(dt.timezone.utc), grace_hours)
    late = []
    for r in rows:
        d = r.get("days_since")
        if d is None or float(d) >= stale_days or missed(r, slot):
            late.append(r)
    return late


def _fmt(r: dict, stale_days: float = DEFAULT_STALE_DAYS, slot: dt.datetime | None = None) -> str:
    """매장 한 줄. 성공 뒤에 시도가 있으면 '마지막 시도 … 실패', 밀렸는데 시도도 없으면 '그 뒤 시도 없음' —
    맥에서 작업이 아예 시작되지 않았는지(꺼짐 · 잠자기 · 자동 실행 등록), 돌다 실패했는지를 가른다(2026-10-18 수집이
    안 돌았을 때 감시 출력만으로는 둘을 구분할 수 없었다). 판정할 일요일 수집 차례(slot)를 놓쳤으면 그 날짜를 앞에."""
    d = r.get("days_since")
    days = "기록 없음" if d is None else f"{float(d):.1f}일 전"
    line = f"  {r.get('slug', '?'):12s} 마지막 성공 {str(r.get('last_ok') or '-')[:19]:19s} ({days})"
    ok, tried = str(r.get("last_ok") or ""), str(r.get("last_attempt") or "")
    failed = ""
    if tried and tried > ok:
        kst = _when(tried).astimezone(KST)
        failed = f"마지막 시도 {kst.month}.{kst.day:02d} {kst:%H:%M}(KST) 실패"
    if slot is not None and missed(r, slot):
        return line + f" · {slot.month}.{slot.day:02d} 일요일 수집 없음 — " + (failed or "시도 없음(맥이 꺼져 있었나요?)")
    if failed:
        return line + " · " + failed
    if d is not None and float(d) >= stale_days:
        return line + " · 그 뒤 시도 없음"
    return line


def evaluate_ops(rows: list[dict], now: dt.datetime, backup_days: float, error_limit: int,
                 required: bool, backup_paused: bool = False) -> tuple[list[str], list[str]]:
    """(실패, 경고). 네트워크와 분리해 테스트한다. rows = ops_health() 결과.
    backup_paused — 수집 쉼(COLLECT_PAUSED) 동안은 백업도 함께 멈추므로 백업 문제는 경고만."""
    bad, warn = [], []
    for r in rows:
        slug = r.get("slug", "?")
        last = r.get("last_backup")
        if last is None:
            (bad if required and not backup_paused else warn).append(f"{slug}: 백업 기록 없음")
        else:
            age = (now - dt.datetime.fromisoformat(str(last).replace("Z", "+00:00"))).total_seconds() / 86400
            if age >= backup_days:
                (warn if backup_paused else bad).append(f"{slug}: 마지막 백업 {age:.1f}일 전")
        n = int(r.get("errors_24h") or 0)
        if n >= error_limit:
            bad.append(f"{slug}: 지난 24시간 화면 오류 {n}건")
    return bad, warn


def fmt_speed(rows: list[dict]) -> list[str]:
    """화면별 속도(0024 ops_speed, 개선 계획 v7) — 기다린 화면의 보통(중간값) · 느린 때(10번 중 가장 느린 1번).
    받아 둔 화면을 바로 보여준 것은 횟수만 — 섞으면 서버가 느린 것이 가려진다.
    0029(v16 P2) 뒤엔 앱 첫 열기 줄에 '— 그중 서버 보통 · 느린 때'(서버 첫 바이트) — 서버 몫과 폰이 그린 몫을 가른다."""
    out = []
    for r in rows:
        p50, p90 = r.get("p50_ms"), r.get("p90_ms")
        instant = int(r.get("instant") or 0)
        waited = int(r.get("opened") or 0) - instant
        speed = (f"보통 {p50 / 1000:.1f}초 · 느린 때 {p90 / 1000:.1f}초 · {waited}번"
                 if p50 is not None and p90 is not None else "기다린 적 없음")
        s50, s90 = r.get("server_p50_ms"), r.get("server_p90_ms")
        if s50 is not None and s90 is not None:
            speed += f" — 그중 서버 보통 {s50 / 1000:.1f}초 · 느린 때 {s90 / 1000:.1f}초"
        out.append(f"  {str(r.get('screen') or '?'):20s} {speed}" + (f" (바로 {instant}번)" if instant else ""))
    return out


KST = dt.timezone(dt.timedelta(hours=9))


def _when(ts: object) -> dt.datetime:
    return dt.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def last_slot(now: dt.datetime) -> dt.datetime:
    """now 와 같거나 앞선 마지막 일요일 수집 차례(일 14:00 KST) — worker/catchup.py last_slot 과 같다."""
    k = now.astimezone(KST)
    slot = (k - dt.timedelta(days=(k.weekday() - SLOT_WEEKDAY) % 7)).replace(
        hour=SLOT_HOUR, minute=0, second=0, microsecond=0)
    return slot if slot <= k else slot - dt.timedelta(days=7)


def judged_slot(now: dt.datetime, grace_hours: float = DEFAULT_SLOT_GRACE_HOURS) -> dt.datetime:
    """판정할 차례 — 유예(grace_hours)가 지난 마지막 일요일 수집 차례. 일요일 15시 감시는 아직 지난주 차례를 본다."""
    return last_slot(now - dt.timedelta(hours=grace_hours))


def missed(r: dict, slot: dt.datetime) -> bool:
    """그 차례 뒤로 성공이 없나. 성공 기록이 아예 없으면 여기선 보지 않는다(evaluate 의 '기록 없음'이 잡는다)."""
    ok = r.get("last_ok")
    return bool(ok) and _when(ok) < slot


def fmt_usage(rows: list[dict], now: dt.datetime) -> list[str]:
    """매장별 사용(ops_usage) — 화면 연 수 · 연락한 손님 수(지난 7일) · 마지막으로 앱을 쓴 때. 숫자만.

    0025(개선 계획 v10 P0) 뒤엔 화면 수가 디자이너 것만이다 — 운영자 폰은 따로 세고(op_7d), 그중 홈 화면 앱으로
    연 비율(app_7d)을 붙이고, 맨 위에 기록 시작(since)을 찍는다('0번'이 며칠 기준인지). 칸이 없으면(0024) 예전 그대로.
    0029(v16 P1) 뒤엔 연락 앞에 '챙길 고객 펼침 N번' — 펼침도 0인지, 펼치는데 연락이 0인지.
    """
    out = []
    marked = any("op_7d" in r for r in rows)
    since = next((r["since"] for r in rows if r.get("since")), None)
    if since:
        out.append(f"  화면 기록 {_when(since).astimezone(KST):%m.%d %H:%M}부터 · 운영자 폰은 따로 셈")
    elif marked:
        out.append("  화면 기록 — 새 앱의 기록이 아직 없음(운영자 폰은 따로 셈)")
    for r in rows:
        last = r.get("last_seen")
        if last:
            days = (now - _when(last)).total_seconds() / 86400
            seen = "오늘" if days < 1 else f"{int(days)}일 전"
        else:
            seen = "기록 없음"
        slug = str(r.get("slug") or "?")
        screens = int(r.get("screens_7d") or 0)
        contacts = int(r.get("contacts_7d") or 0)
        if "op_7d" not in r:  # 0024 — 매장 단위(운영자 폰이 섞인다)
            out.append(f"  {slug:12s} 화면 {screens}번 · 연락 {contacts}명 · 마지막 사용 {seen}")
            continue
        app, op = int(r.get("app_7d") or 0), int(r.get("op_7d") or 0)
        share = f"(앱 {round(app * 100 / screens)}%)" if screens else ""
        opens = f" · 챙길 고객 펼침 {int(r.get('care_opens_7d') or 0)}번" if "care_opens_7d" in r else ""
        out.append(f"  {slug:12s} 디자이너 화면 {screens}번{share}{opens} · 연락 {contacts}명 · 마지막 사용 {seen}"
                   + (f" · 운영자 폰 {op}번" if op else ""))
    return out


def fmt_csp(rows: list[dict]) -> list[str]:
    """CSP 막힌 것(0026 ops_csp, 개선 계획 v14 P0 · v16 P3) — 지난 7일 규칙 · 출처별 건수. 출처와 숫자만."""
    if not rows:
        return ["  어긋남 없음"]
    return [f"  {str(r.get('directive') or '?'):16s} {str(r.get('blocked') or '?'):40s} {int(r.get('n') or 0)}번" for r in rows]


def mb_text(n: float) -> str:
    """'4.3MB' · '52MB' — 10MB 아래만 소수 한 자리. 반올림을 정수로 해서 운영 숫자 화면(web/lib/ops-view mbText)과 같다."""
    v = (n or 0) / MB
    if v < 10:
        t = int(v * 10 + 0.5)
        return f"{t // 10}.{t % 10}MB"
    return f"{int(v + 0.5)}MB"


def fmt_db_size(rows: list[dict], limit_mb: int = DEFAULT_DB_LIMIT_MB,
                warn_mb: int = DEFAULT_DB_WARN_MB) -> tuple[list[str], list[str]]:
    """(출력 줄, 실패 줄). 0028 ops_db_size — 'total' 한 줄 + 큰 표들(바이트)."""
    total = next((int(r.get("bytes") or 0) for r in rows if r.get("part") == "total"), None)
    if total is None:
        return ["  용량을 못 읽었다(전체 줄 없음)"], []
    pct = int(total / (limit_mb * MB) * 100 + 0.5)
    over = total >= warn_mb * MB
    lines = [f"  전체 {mb_text(total)} / 무료 {limit_mb}MB ({pct}%)" + (f" · 경고 {warn_mb}MB 넘음" if over else "")]
    tables = sorted((r for r in rows if r.get("part") != "total"), key=lambda r: -int(r.get("bytes") or 0))
    if tables:
        lines.append("  큰 표: " + " · ".join(f"{r.get('part')} {mb_text(int(r.get('bytes') or 0))}" for r in tables))
    bad = [f"DB 용량 {mb_text(total)} — 무료 한도 {limit_mb}MB 의 {pct}%(경고 {warn_mb}MB)"] if over else []
    return lines, bad


def report_db_size(url: str, key: str) -> list[str]:
    """DB 용량(0028) — 경고선을 넘으면 실패 줄을 돌려준다. 0028 전 · 조회 실패는 한 줄만(실패로 만들지 않는다)."""
    limit = int(os.environ.get("DB_LIMIT_MB") or DEFAULT_DB_LIMIT_MB)
    warn = int(os.environ.get("DB_WARN_MB") or DEFAULT_DB_WARN_MB)
    try:
        rows = fetch(url, key, "ops_db_size")
    except urllib.error.HTTPError as exc:
        hint = LOCKED if exc.code in (401, 403) else "0028_db_size.sql 을 적용했는지 확인하세요"
        print(f"\nDB 용량 — 조회 실패 HTTP {exc.code} — {hint}")
        return []
    except Exception as exc:  # noqa: BLE001
        print(f"\nDB 용량 — 조회 실패: {exc}")
        return []
    lines, bad = fmt_db_size(rows, limit, warn)
    print(f"\nDB 용량 — 무료 한도 {limit}MB, {warn}MB 넘으면 알림")
    print("\n".join(lines))
    if bad:
        print("X " + bad[0])
        print("   큰 표부터 보세요 — playbook/OPERATIONS_APP.md §6 'DB 용량'")
    return bad


def report_csp(url: str, key: str) -> None:
    """CSP 막힌 것(0026) — 막는 정책(v16 P3)에 무엇이 걸렸나. 실패로 만들지 않는다. 0026 전이면 한 줄만."""
    try:
        rows = fetch(url, key, "ops_csp")
    except urllib.error.HTTPError as exc:
        hint = LOCKED if exc.code in (401, 403) else "0026_csp_reports.sql 을 적용했는지 확인하세요"
        print(f"\nCSP(막기) — 조회 실패 HTTP {exc.code} — {hint}")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"\nCSP(막기) — 조회 실패: {exc}")
        return
    print("\nCSP(막기) — 지난 7일 막힌 것(규칙 · 출처 · 건수)")
    print("\n".join(fmt_csp(rows)))


def report_speed_usage(url: str, key: str) -> None:
    """화면 속도 · 매장별 사용(0024) — 알려 주기만 하고 실패로 만들지 않는다. 다음 개선(v7 P1 · P2)을 정하는 숫자."""
    try:
        speed = fetch(url, key, "ops_speed")
        usage = fetch(url, key, "ops_usage")
    except urllib.error.HTTPError as exc:
        hint = LOCKED if exc.code in (401, 403) else "0024_speed_usage.sql 을 적용했는지 확인하세요"
        print(f"\n! 화면 속도 · 사용 수 조회 실패 HTTP {exc.code} — {hint}")
        return
    except Exception as exc:  # noqa: BLE001
        print(f"\n! 화면 속도 · 사용 수 조회 실패: {exc}")
        return
    print("\n화면 속도 — 지난 7일 (누른 순간 → 내용이 뜬 순간, 받아 둔 화면은 '바로')")
    print("\n".join(fmt_speed(speed)) if speed else "  아직 기록 없음")
    print("\n매장별 사용 — 지난 7일")
    print("\n".join(fmt_usage(usage, dt.datetime.now(dt.timezone.utc))) if usage else "  아직 기록 없음")


def _post(url: str, key: str, fn: str, body: dict) -> list[dict]:
    req = urllib.request.Request(
        url.rstrip("/") + f"/rest/v1/rpc/{fn}",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 (고정 호스트)
        return json.loads(r.read().decode("utf-8"))


def fetch(url: str, key: str, fn: str = "sync_health") -> list[dict]:
    """운영 숫자 함수 하나. 0027 뒤엔 감시 열쇠(OPS_WATCH_KEY — 운영 숫자만 여는 값, 서비스 키 아님)를 본문에 넣어야
    숫자를 준다(개선 계획 v15 P2). 열쇠는 주소가 아니라 본문으로 — 주소는 기록에 남는다. 0027 전 함수엔 p_key 자리가
    없어 404(PGRST202)가 나므로 그때만 예전처럼 빈 본문으로 다시 부른다."""
    watch = os.environ.get("OPS_WATCH_KEY", "").strip()
    if watch:
        try:
            return _post(url, key, fn, {"p_key": watch})
        except urllib.error.HTTPError as exc:
            if exc.code != 404:
                raise
    return _post(url, key, fn, {})


LOCKED = "0027 뒤라면 감시 열쇠(GitHub 비밀값 OPS_WATCH_KEY)가 없거나 틀렸다 — playbook/OPERATIONS_APP.md §4"


def notify(webhook: str, late: list[dict], stale_days: float) -> None:
    """지연 알림을 외부로. 저장소가 공개라 로그에 남는 문구는 일부러 중립적으로 쓴다."""
    body = json.dumps({
        "text": "Mirrorball 일요일 수집이 빠졌거나 데이터 갱신이 "
                f"{stale_days:g}일 이상 지연됐습니다 ({len(late)}곳). 맥 수집 작업을 확인해주세요.",
        "detail": [{"slug": r.get("slug"), "days_since": r.get("days_since")} for r in late],
    }).encode("utf-8")
    try:
        req = urllib.request.Request(webhook, data=body,
                                     headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=TIMEOUT):
            pass
        print("  알림 전송됨")
    except Exception as exc:  # noqa: BLE001 — 알림 실패가 판정을 덮지 않게
        print(f"  알림 전송 실패(판정은 유효): {exc}")


def main() -> int:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_ANON_KEY", "").strip()
    if not url or not key:
        print("X SUPABASE_URL / SUPABASE_ANON_KEY 가 없습니다 (저장소 Secrets 확인)")
        return 1
    stale_days = float(os.environ.get("STALE_DAYS") or DEFAULT_STALE_DAYS)
    grace = float(os.environ.get("SLOT_GRACE_HOURS") or DEFAULT_SLOT_GRACE_HOURS)
    now = dt.datetime.now(dt.timezone.utc)
    slot = judged_slot(now, grace)

    try:
        rows = fetch(url, key)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        print(f"X 조회 실패 HTTP {exc.code}: {detail}")
        if exc.code in (401, 403):
            print(f"  → {LOCKED}")
        elif exc.code == 404:
            print("  → 0022_sync_health.sql 을 적용했는지 확인하세요(함수가 없음)")
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"X 조회 실패: {exc}  (프로젝트가 일시정지 상태일 수 있습니다)")
        return 1

    if not rows:
        print("X 수집 기록이 아예 없습니다 — 한 번도 성공하지 않았거나 테넌트가 없습니다")
        return 1

    paused = os.environ.get("COLLECT_PAUSED", "").strip()
    if paused:
        p = dt.date.fromisoformat(paused)
        print(f"테넌트 {len(rows)}곳 · 수집 쉼 — {p.month}.{p.day:02d}부터(운영자 결정) · 수집 · 백업 지연은 실패로 치지 않는다\n")
    else:
        print(f"테넌트 {len(rows)}곳 · 판정할 일요일 수집 {slot.month}.{slot.day:02d} {SLOT_HOUR}시 · 지연 기준 {stale_days:g}일\n")
    for r in sorted(rows, key=lambda x: (x.get("days_since") is None, -(float(x.get("days_since") or 0)))):
        print(_fmt(r, math.inf, None) if paused else _fmt(r, stale_days, slot))

    late = [] if paused else evaluate(rows, stale_days, now, grace)
    ops_bad = check_ops(url, key, paused=bool(paused))
    size_bad = report_db_size(url, key)
    report_speed_usage(url, key)
    report_csp(url, key)
    profile_url = os.environ.get("PROFILE_URL", "").strip()
    profile_bad = check_profile(profile_url) if profile_url else []
    if not late and not ops_bad and not size_bad and not profile_bad:
        print("\n정상 — 모두 기준 안입니다.")
        return 0

    if late:
        print(f"\nX 갱신 지연 {len(late)}곳 — 맥 수집 작업을 확인해주세요.")
        print("   맥에서:  .venv/bin/python worker/sync_log.py")
        print("            launchctl list | grep mirrorball")
        print("            tail -40 ~/Library/Logs/Mirrorball/collect.out.log")
        if any(not (str(r.get("last_attempt") or "") > str(r.get("last_ok") or "")) for r in late):
            print("   '시도 없음' — 맥에서 작업이 시작되지 않았다(꺼짐 · 잠자기 · 자동 실행 등록). 맥을 켜고 로그인하면")
            print("   밀린 수집이 한 번 돈다(com.mirrorball.catchup — 등록 안 됐으면 install_schedule.sh collect). 바로 돌리려면:")
            print("            FORCE=1 bash worker/run_mac.sh   (백업도 따라 돈다)")
        webhook = os.environ.get("ALERT_WEBHOOK", "").strip()
        if webhook:
            notify(webhook, late, stale_days)
    return 1


def check_ops(url: str, key: str, paused: bool = False) -> list[str]:
    """백업·화면 오류(0023 ops_health). 실패 줄을 돌려준다 — 없으면 정상. paused — 수집 쉼(백업도 멈춤)."""
    since = os.environ.get("BACKUP_REQUIRED_SINCE", "").strip()
    required = bool(since) and dt.date.today().isoformat() >= since
    why = "수집 쉼 동안은 경고만 — 백업도 맥 수집과 함께 멈췄다" if paused else f"아직 경고만 — {since or '기한 미정'}부터 실패"
    try:
        rows = fetch(url, key, "ops_health")
    except urllib.error.HTTPError as exc:
        msg = (f"운영 기록 조회 실패 HTTP {exc.code} — "
               + (LOCKED if exc.code in (401, 403) else "0023_ops_events.sql 을 적용했는지 확인하세요"))
        if required:
            print(f"\nX {msg}")
            return [msg]
        print(f"\n! {msg} (아직 경고만 — {since or '기한 미정'}부터 실패)")
        return []
    except Exception as exc:  # noqa: BLE001
        print(f"\n! 운영 기록 조회 실패: {exc}")
        return []
    bad, warn = evaluate_ops(
        rows, dt.datetime.now(dt.timezone.utc),
        float(os.environ.get("BACKUP_DAYS") or DEFAULT_BACKUP_DAYS),
        int(os.environ.get("ERROR_LIMIT") or DEFAULT_ERROR_LIMIT),
        required,
        backup_paused=paused,
    )
    for w in warn:
        print(f"! {w} ({why})")
    if bad:
        print("\nX 운영 기록 — " + " · ".join(bad))
        print("   백업: 맥에서 .venv/bin/python worker/backup.py  (일요일 수집 직후 자동)")
        print("   화면 오류: Cloudflare 로그에서 같은 시각 오류를 찾아보세요(기록엔 화면 경로·오류 번호만 있다)")
    else:
        print("\n운영 기록 정상 — 백업·화면 오류 기준 안")
    return bad


def probe_page(url: str) -> dict:
    """손님처럼 연다(https 인증서 확인 · 넘겨주기 따라감). {status, og_url, error}."""
    req = urllib.request.Request(url, headers={"User-Agent": "mirrorball-sync-health"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 (고정 주소 — 워크플로 PROFILE_URL)
            m = _OG_URL_RE.search(r.read(500_000).decode("utf-8", "replace"))
            return {"status": r.status, "og_url": m.group(1) if m else None, "error": None}
    except urllib.error.HTTPError as exc:
        return {"status": exc.code, "og_url": None, "error": f"HTTP {exc.code}"}
    except Exception as exc:  # noqa: BLE001 — 이름 풀이 · 인증서 · 시간 초과 모두 '안 열림'
        return {"status": None, "og_url": None, "error": f"{type(exc).__name__}: {exc}"[:200]}


def cert_days_left(host: str, now: dt.datetime) -> float:
    """https 인증서 만료까지 남은 날."""
    import socket
    import ssl

    with socket.create_connection((host, 443), timeout=TIMEOUT) as sock:
        with ssl.create_default_context().wrap_socket(sock, server_hostname=host) as s:
            not_after = s.getpeercert()["notAfter"]
    exp = dt.datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), dt.timezone.utc)
    return (exp - now).total_seconds() / 86400


def rdap_url(domain: str) -> str:
    """도메인 등록 정보(RDAP — 공개 · 키 없음). .com · .net 은 등록소(Verisign)에 바로, 그 밖은 rdap.org 가 넘겨준다."""
    if domain.endswith((".com", ".net")):
        return f"https://rdap.verisign.com/{domain.rsplit('.', 1)[1]}/v1/domain/{domain}"
    return f"https://rdap.org/domain/{domain}"


def rdap_expiry(doc: dict) -> dt.datetime | None:
    """RDAP 응답에서 도메인 만료 시각."""
    for ev in doc.get("events") or []:
        if ev.get("eventAction") == "expiration" and ev.get("eventDate"):
            return dt.datetime.fromisoformat(str(ev["eventDate"]).replace("Z", "+00:00"))
    return None


def domain_expiry(domain: str) -> dt.datetime | None:
    req = urllib.request.Request(rdap_url(domain), headers={"Accept": "application/rdap+json"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as r:  # noqa: S310 (고정 호스트)
        return rdap_expiry(json.loads(r.read().decode("utf-8")))


def evaluate_profile(url: str, page: dict, cert_days: float | None, expiry: dt.datetime | None,
                     now: dt.datetime, warn_days: float = DEFAULT_DOMAIN_WARN_DAYS,
                     fail_days: float = DEFAULT_DOMAIN_FAIL_DAYS) -> tuple[list[str], list[str], str]:
    """손님용 프로필 판정 — (실패 줄, 알림 줄, 요약 한 줄)."""
    bad: list[str] = []
    warn: list[str] = []
    opened = not page.get("error") and page.get("status") == 200
    if not opened:
        bad.append(f"{url} 이 열리지 않는다 — {page.get('error') or page.get('status')}")
    elif page.get("og_url") != url:
        bad.append(f"{url} 이 열리긴 하는데 프로필이 아니다(og:url {page.get('og_url') or '없음'})"
                   " — 도메인이 만료돼 등록 업체 안내 페이지가 떴을 수 있다")
        opened = False
    if cert_days is None:
        warn.append("https 인증서 날짜를 읽지 못했다")
    elif cert_days <= CERT_FAIL_DAYS:
        bad.append(f"https 인증서가 {cert_days:.0f}일 뒤 만료 — GitHub 이 새로 받지 못하고 있다")
    days = None if expiry is None else (expiry - now).total_seconds() / 86400
    if days is None:
        warn.append("도메인 만료일을 읽지 못했다(RDAP)")
    elif days <= fail_days:
        bad.append(f"도메인이 {days:.0f}일 뒤({expiry:%Y-%m-%d}) 만료 — 가비아에서 연장하세요")
    elif days <= warn_days:
        warn.append(f"도메인 만료 {expiry:%Y-%m-%d}({days:.0f}일 남음) — 가비아 자동 연장이 켜져 있으면 곧 연장된다")
    summary = " · ".join([
        "열림" if opened else "안 열림",
        f"인증서 {cert_days:.0f}일 남음" if cert_days is not None else "인증서 ?",
        f"도메인 {expiry:%Y-%m-%d}까지({days:.0f}일)" if days is not None else "도메인 만료일 ?",
    ])
    return bad, warn, summary


def check_profile(url: str) -> list[str]:
    """손님용 프로필 도메인 — 실패 줄을 돌려준다(없으면 정상). 출력은 여기서 한다."""
    from urllib.parse import urlparse

    host = urlparse(url).hostname or ""
    now = dt.datetime.now(dt.timezone.utc)
    page = probe_page(url)
    if page.get("status") is None:              # 이름 풀이 · 연결이 잠깐 흔들린 것일 수 있다 — 한 번 더
        time.sleep(10)
        page = probe_page(url)
    try:
        cert = cert_days_left(host, now)
    except Exception:  # noqa: BLE001
        cert = None
    try:
        expiry = domain_expiry(host.removeprefix("www."))
    except Exception:  # noqa: BLE001
        expiry = None
    bad, warn, summary = evaluate_profile(
        url, page, cert, expiry, now,
        float(os.environ.get("DOMAIN_WARN_DAYS") or DEFAULT_DOMAIN_WARN_DAYS),
        float(os.environ.get("DOMAIN_FAIL_DAYS") or DEFAULT_DOMAIN_FAIL_DAYS),
    )
    print(f"\n손님용 프로필 — {url}")
    print(f"  {summary}")
    for w in warn:
        print(f"! {w}")
    if bad:
        print("X 손님용 프로필 — " + " · ".join(bad))
        print("   가비아: 도메인 만료일 · 자동 연장(결제 카드) · DNS 관리툴의 A 넷(185.199.108~111.153) · www CNAME")
        print(f"   GitHub: 저장소 Settings → Pages 에 {host} 가 있고 DNS check 가 초록인지(인증서가 막히면 지웠다 다시 저장)")
    return bad


if __name__ == "__main__":
    raise SystemExit(main())
