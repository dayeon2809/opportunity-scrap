# POPOK Supabase 의존성 검토

원격 POPOK `main`의 `6cfb976`과 기회 기능 브랜치의 `3a7d106`을 읽기 전용으로 확인했습니다. 운영 DB 라이브 조회에 사용할 읽기 권한 DSN은 이번 환경에 없었습니다. 따라서 데이터 계약 및 확인된 의존성의 근거는 커밋과 기존 스키마 스냅샷입니다.

| 기능 | 코드에서 확인한 역할 | 전환 판단 |
| --- | --- | --- |
| Supabase PostgreSQL·PostgREST | 기회 조회와 관리자 경로가 Supabase 클라이언트를 통해 테이블과 조회 정책에 접근 | 검수·관리자는 유지. 공개 공고만 API 비교 후 읽기 전환 검토 |
| Auth | 로그인, 사용자 확인, 보호 경로에서 세션과 사용자 ID 사용 | 유지. 향후 Cognito 도입은 UUID 매핑 검증 필요 |
| Storage | 작품 및 포트폴리오 미디어와 저장소 정책 | 유지. S3 이전은 객체·URL과 권한을 별도 검증 |
| Realtime | 채팅 의존 여부와 발행 테이블 목록의 운영 설정은 추가 확인 필요 | 공고 데이터 전환과 독립 |
| Edge Functions | 이 저장소의 공고 직접 호출 의존성은 확인되지 않음. 운영 등록 함수 목록 확인 필요 | 기타 기능은 유지 |
| RLS | 기회 공개 조회, 프로필·작품·파일 정책 | RDS에는 별도 DB 역할·뷰와 앱 인증이 필요. Supabase 기존 정책 유지 |
| RPC | 대화 서버 코드에서 RPC 사용 | 유지. 해외 staging RPC는 기회 전용 |
| 트리거·확장 | `auth.users` 참조, 대화·포트폴리오 마이그레이션, 기회 계약의 갱신과 `pgcrypto` | DDL·버전·종속 객체 검증 후 공고 범위에 필요한 것만 재현 |
| 사용자 ID 및 FK | 프로필·포트폴리오·작품 FK 연계 | 공고용 새 사용자 ID 발급 없이 기존 Auth UUID 보존 |

회원·작품·채팅·미디어를 공고와 함께 마이그레이션하지 않습니다. 운영 비교 시 `information_schema`, `pg_policies`, `pg_trigger`, `pg_extension`, 함수 시그니처와 FK를 읽기 전용 세션에서 조회하고 배포 대상과 비교합니다. [POPOK 기회 DDL](https://github.com/dayeon2809/popok-demo2/blob/3a7d106d9ab134d487a954279417c646a8e723ad/supabase/migrations/20260812000000_create_opportunities.sql) · [운영 스키마 조회 SQL](https://github.com/dayeon2809/popok-demo2/blob/6cfb976d8f7faf95b283b019d1b0e69f467252f8/supabase/schema-snapshots/production_introspection_queries.sql)
