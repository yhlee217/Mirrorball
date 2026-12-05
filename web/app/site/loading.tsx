import { SkeletonSeen } from '@/components/screen-timer';
import { BackButton } from '@/components/back-button';
import { Block, Line } from '@/components/skeleton';

/** 손님 페이지 관리 뼈대 — 미리보기 카드 · 큰 버튼 둘 · 일정 카드 자리(components/skeleton). */
export default function Loading() {
  return (
    <main className="wrap" aria-busy="true">
      <SkeletonSeen />
      <div className="bar">
        <BackButton fallback="/settings" />
        <div className="ttl" style={{ marginLeft: 10 }}>손님 페이지</div>
      </div>
      <div className="body skw">
        <div className="card" style={{ padding: '14px 15px' }}>
          <Line w={120} h={11} style={{ marginBottom: 12 }} />
          <Block w="100%" h={170} />
        </div>
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 8, marginBottom: 14 }}>
          <Block w="100%" h={72} />
          <Block w="100%" h={72} />
        </div>
        <div className="card" style={{ padding: '14px 15px' }}>
          {[0, 1, 2].map((i) => (
            <Line key={i} w={i === 2 ? 180 : 240} h={13} style={{ marginBottom: i === 2 ? 0 : 14 }} />
          ))}
        </div>
      </div>
    </main>
  );
}
