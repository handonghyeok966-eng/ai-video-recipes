# AI 영상 연출 레시피

AI 영상 제작(Veo 3.1, Kling 3.0, Seedance 2.5, Runway Gen-4.5, Wan 등)을 위한 장면별 카메라 무빙·프롬프트·제작 방식·모델 비교 가이드 정적 웹사이트입니다.

## 구성
- `index.html` — 단일 페이지 웹사이트 (별도 빌드 없음, 정적 파일 그대로 배포)
- `dolly_in.mp4`, `dolly_out.mp4`, `orbit.mp4`, `drone_pullback.mp4` — 장면별 실제 AI 생성 예시 클립

## 배포
Cloudflare Pages에 이 저장소를 연결해 정적 사이트로 배포합니다.
- Production branch: `main`
- Build command: (비움)
- Build output directory: `/`
