# POPOK 공고 API 계약

POPOK의 기회 기능 브랜치에 관리자 조회·갱신 API와 공개 서버 조회가 이미 존재합니다. 아래 계약은 전환 검증용 읽기 인터페이스로 구현했습니다. 실제 통합 시 기존 관리 기능을 재사용합니다. [기회 저장소와 API](https://github.com/dayeon2809/popok-demo2/tree/3a7d106d9ab134d487a954279417c646a8e723ad/lib/opportunities)

| 엔드포인트 | 용도 |
| --- | --- |
| GET `/v1/opportunities` | 공개 모집 중 공고. 범위·국가·장르·작품 지원·한국 자격·지원 여부·키워드 |
| GET `/v1/opportunities/{id}` | UUID 기준 상세 |
| GET `/v1/opportunities/countries` / `genres` / `statistics` | 공개 데이터의 국가·장르·국내외 집계 |
| GET `/v1/opportunities/closing-soon` | 정확한 시각으로 향후 7일 안에 마감되는 공고 |
| GET `/v1/admin/opportunities/pending` | 검수 대기 공고 |
| POST `/v1/admin/opportunities/{id}/approve` / `reject` | 검수 판단 기록 |
| GET `/v1/admin/crawl-runs` | 최신 수집처 상태 |

일반 목록은 최신 갱신, 마감 목록은 마감 순으로 정렬합니다. 동일 시각의 자료는 UUID로 순서를 결정하고 커서에 두 값을 보존합니다. 기본 25건과 최대 100건을 지원합니다. 공개 뷰는 운영 게시, 관리자 승인, 서비스 검증, 공식 검증과 현재 접수 기간을 모두 확인합니다. 한국 지원이 제한된 공고는 공개 목록에서 제외합니다. 승인 API가 변경하는 상태는 관리자 검수입니다. API의 관리자와 읽기 역할에 서로 다른 DB 권한을 부여합니다.

`postgres/api_preview.sql`과 `postgres/api_roles.sql`을 개발 관리자 권한으로 적용한 뒤 `scripts/preview_api.py`를 실행합니다. `DATABASE_URL`에는 읽기 계정 DSN을, 관리자 기능이 필요한 경우에는 `PREVIEW_ADMIN_DATABASE_URL`과 별도의 로컬 `PREVIEW_ADMIN_TOKEN`을 설정합니다. 서버는 127.0.0.1에서만 수신합니다. 운영에서는 기존 인증 토큰의 발행자·수신자·관리자 권한을 백엔드에서 검증하고 별도 데이터베이스 역할로 매핑합니다. [OpenAPI 명세](../postgres/openapi.json)

## 해외 기회 연결

개발 DB에서 기존 SQL 다음에 `postgres/api_global.sql`을 적용합니다. 공개 `GET /v1/opportunities/global`과 `GET /v1/opportunities/global/{id}`는 승인·공개·검증 및 모집 상태를 모두 충족한 행의 허용 필드만 제공합니다. 기존 `catalog`에 JSON 상세 필드를 추가하며 국내 행과 이전 데이터는 복사하거나 수정하지 않습니다.

검수 도구는 서버에서 별도 리뷰어 계정과 토큰으로 `GET /v1/admin/opportunities/global-editorial`을 호출합니다. 최신 감사 결과의 공식 검증과 관리자 승인 정보를 독립적으로 전달합니다. 신규 후보는 draft, needs_review, is_verified=false가 기본값입니다. 기존 카탈로그에 정식 ID가 있는 경우 해당 UUID를 재사용합니다. 운영 연결은 신뢰된 서버 간 통신으로 구성합니다.
