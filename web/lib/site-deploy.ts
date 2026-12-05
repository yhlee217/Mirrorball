/**
 * 손님 페이지 배포를 바로 한 번 돌린다(개선 계획 v18 P1) — GitHub Actions `deploy-github-pages`(gh-pages.yml) 수동 실행.
 * 배포는 저장소 YAML 위에 앱에서 고친 내용(0030 site_content)을 덮어 빌드한다 — 1~3분 뒤 손님 페이지에 반영.
 *
 * 토큰(GITHUB_DEPLOY_TOKEN, Cloudflare 비밀값)은 이 저장소의 'Actions 읽기 · 쓰기'만 있는 것 — 작업을 돌리고 멈출 수만 있고
 * 코드는 못 바꾼다(playbook/OPERATIONS_APP.md §4 0030). 없으면 false — 저장은 되고, 다음 배포(저장소가 바뀔 때) 반영된다.
 */
export const DEPLOY_WORKFLOW = 'gh-pages.yml';

export async function dispatchDeploy(env: Record<string, string | undefined> = process.env): Promise<boolean> {
  const token = env.GITHUB_DEPLOY_TOKEN;
  if (!token) return false;
  const repo = env.GITHUB_DEPLOY_REPO || 'yhlee217/Mirrorball';
  const ref = env.GITHUB_DEPLOY_REF || 'claude/charming-planck-hmgazi';
  try {
    const r = await fetch(`https://api.github.com/repos/${repo}/actions/workflows/${DEPLOY_WORKFLOW}/dispatches`, {
      method: 'POST',
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: 'application/vnd.github+json',
        'X-GitHub-Api-Version': '2022-11-28',
        'User-Agent': 'mirrorball-app',
        'Content-Type': 'application/json',
      },
      body: JSON.stringify({ ref }),
    });
    return r.status === 204;
  } catch {
    return false;
  }
}
