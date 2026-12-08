# 해외 공고 검증 및 Supabase 스테이징 계약

## 기존 POPOK 계약

POPOK의 기회 기능 브랜치 SQL에서 `public.opportunities.source`는 `manual`, `artmore`, `gokams_notice`, `gokams_event`, `artnuri`만 허용합니다. `(source, external_id)`와 `(source, canonical_source_url)`에 각각 유일 제약이 있고, 공개 조회는 `published / approved / is_verified=true` 정책을 사용합니다. 시간 필드는 `timestamptz`입니다. 공개 기본 브랜치와 기회 기능 브랜치 사이에는 구현 차이가 있으며 실제 운영 스키마는 배포 승인 이후 대조할 항목입니다. [POPOK 기회 테이블 마이그레이션](https://github.com/dayeon2809/popok-demo2/blob/3a7d106d9ab134d487a954279417c646a8e723ad/supabase/migrations/20260812000000_create_opportunities.sql) · [공개 조회 코드](https://github.com/dayeon2809/popok-demo2/blob/3a7d106d9ab134d487a954279417c646a8e723ad/lib/opportunities/repository.ts)

`global_opportunity_staging`은 해외 공고의 출처 ID와 정밀한 날짜·시간 정보, 근거 및 신청 링크 상태를 독립적으로 보관합니다. 신규 데이터의 검수 상태는 `needs_review`입니다. 기존 테이블의 제약, 정책, 데이터와 국내 파이프라인의 쓰기 경로는 유지합니다. 직전 단계에서 작성한 기존 테이블 변경안은 [이전 제안](../supabase/manual-migrations/202612070001_global_opportunity_details_proposal.sql)에 보관합니다.

## SQLite와 필드 매핑

`opportunities`는 `(source, external_id)`가 기본 키입니다. `raw_json`과 `normalized_json`은 수집 당시 자료이며 `global_validation_runs`는 실행 시각과 전수 감사 결과를 보존합니다. 검증 명령은 저장된 수집 행을 새 사실로 덮어쓰지 않습니다. 새 감사는 별도 스냅샷으로 남습니다.

| 항목 | 감사 JSON / 스테이징 |
| --- | --- |
| 출처 ID와 외부 ID | `source`, `external_id` |
| 공식 공고와 회차 | `official_url`, `official_key` |
| 원문·한국어 제목, 요약, 유형 | `title`, `title_ko`, `summary_ko`, `type` |
| 주최기관, 해외 범위, 국가·도시·지역·장르 | `organizer`, `scope`, `country`, `city`, `region`, `genres` |
| 공식 원문, 신청 링크 상태와 일정 | `official_url`, `application`, `status`, `schedule`, `schedule_evidence` |
| 지원 단위와 작품 조건 | `matching.application_units`, `eligible_genres`, `work_format`, `work_duration`, `performer_count`, `technical_requirements`, `premiere_requirement`, `touring_available` |
| 한국 지원 가능성과 근거 | `matching.korea_eligibility`, `eligibility_evidence` |
| 재정 지원과 신청비 | `matching.funding_amount`, `travel_support`, `airfare_support`, `accommodation_support`, `performance_fee`, `performance_fee_amount`, `production_support`, `production_budget`, `application_fee` |
| 감사 시각, KST 기준 확인일과 검수 | `validated_at`, `last_verified_date`, `review_status` |
| 구조화된 상세 정보 | `payload` 안의 내보내기 레코드 전체 |

시간대 없는 날짜는 원문 날짜로 보관합니다. 원문이 특정 날짜 종료 시점을 명시한 경우에만 다음 날 00:00을 배타적 경계로 계산합니다. 신청 링크의 `reachable`은 공개 GET 성공을 뜻합니다. 접수 완료나 제출 성공을 보장하는 지표로 사용하지 않습니다. 공고에 적힌 신청 링크를 읽을 수 없거나 사이트에서 방어 정책으로 제한하면 해당 상태를 그대로 기록합니다.

금액은 통화와 원문 표기 단위를 확인한 뒤 문자열로 저장합니다. 항공료와 일반 교통·여행비는 독립적으로 집계합니다. 여러 트랙의 시간이 다르면 옵션으로 보존합니다. `application_units`에서 작품은 신청서의 제출 대상이며 개인과 단체는 제출 주체입니다. 편집 검증 규칙의 값은 현재 공식 문서에서 해당 근거 문구가 일치할 때만 적용합니다.

## 로컬 실행과 보호 조건

```bash
python scripts/validate_global.py --output reports/global-audit.json
python scripts/export_global.py --format staging-plan --output reports/global-staging-plan.json
python scripts/export_global.py --format staging-batch --output reports/global-staging-batch.json
python scripts/export_global.py --active-only --output reports/global-active.json
```

`--existing`에 별도로 확보한 스테이징 JSON 스냅샷을 전달하면 신규, 동일, 재검증, 갱신, 오래된 변경, 키 충돌로 구분합니다. 계획과 배치에는 내보내기 시점의 모집 중 공고만 포함됩니다. 운영 인터페이스는 로컬에서 실행되며 [버전 1 JSON Schema](../schemas/global-opportunities.v1.schema.json)로 구조를 확인합니다.

[스테이징 SQL](../supabase/migrations/202612080001_global_opportunity_staging.sql)은 트랜잭션에서 별도 테이블과 서비스 롤 전용 upsert 함수를 추가합니다. 기본 키는 `(source, external_id)`이고 공식 URL과 회차에서 계산한 `official_key`에도 유일 제약을 적용합니다. 동일 타임스탬프 재실행은 멱등입니다. 더 최근 검증만 필드를 갱신하며 검수 상태와 최초 생성 시각은 그대로 유지합니다. 다른 출처 키에 공식 키가 이미 있으면 충돌을 반환하고 해당 SQL 배치를 롤백합니다.

운영 적용 전에는 실제 테이블 계약과 권한을 대조하고 스테이징 스냅샷을 저장합니다. 승인된 적용은 작은 배치로 나눠 반환 행 수와 오류를 기록합니다. 실패한 배치는 SQL 트랜잭션에서 자동 복구됩니다. 부분 적용 후 복구가 필요한 경우 배치별 출처 키를 기준으로 승인된 이전 스냅샷과 대조해 스테이징 행만 복원합니다. 기존 `opportunities` 행을 복구 대상으로 삼을 필요는 없습니다.

격리 테스트는 POPOK 원본 마이그레이션과 위 SQL을 실행해 기존 제약, 권한, 신규 삽입, 재시도, 최신성, 검수 보호, 중복 시 롤백 및 기존 행 보존을 확인합니다. [실행 코드](../tests/verify_staging.mjs)

## POPOK 기회 탭 필터 매핑

| 필터 | 예정 데이터 |
| --- | --- |
| 국내·해외 | 기존 국내 행과 해외 `payload.scope = international` |
| 국가·장르 | `payload.country`, `payload.genres` |
| 개인·단체·작품 | `payload.matching.application_units` |
| 항공·숙박·공연료 | 각각 `airfare_support`, `accommodation_support`, `performance_fee`의 명시적 `true` |
| 한국 지원 가능 | `korea_eligibility = eligible` 또는 별도로 표시할 `conditional` |
| 마감 임박 | `schedule.deadline_at` 우선. 시각 미확인 건은 원문 날짜 정밀도로 처리 |

현재 공개 기회 탭은 기존 테이블과 공개 정책을 사용합니다. 향후 연결 시 신규 스테이징 행을 검수한 뒤 게시하고, 표시할 때 현재 마감 시각을 다시 비교합니다. 스테이징 배치 생략은 기존 행의 삭제 명령이 아니므로 운영에 연결할 때에는 종료 상태를 반영할 경로와 검증 유효기간도 정해야 합니다.

## 운영 설정과 검증

승인 요청 전에 읽기 전용 연결로 `information_schema.columns`, `pg_policies`, `pg_constraint`와 기회 테이블의 기존 상태별 건수를 확인합니다. GitHub에서 확인한 기회 기능 브랜치 계약을 격리 DB에 재현했습니다. 운영 스키마를 직접 확인할 읽기 전용 접속 설정은 아직 없습니다.

1. Supabase 환경과 프로젝트를 확인하고 승인된 운영 읽기 계정 또는 SQL 콘솔에서 실제 스키마를 비교합니다. 기존 국내 행의 키·상태 및 스테이징 스냅샷을 확보하고 복구 시점을 기록합니다.
2. 승인된 환경에서 `202612080001_global_opportunity_staging.sql`을 적용한 뒤 `202612080002_global_review_and_batch_log.sql`을 적용합니다. 변경 범위는 해외 스테이징에 추가하는 초안·공식 검증 필드, 배치 로그 테이블, 서비스 역할 전용 RPC입니다. 기존 POPOK 공고 테이블에는 행이나 열을 추가하지 않습니다.
3. 운영 반영 승인이 있을 때에만 비밀 관리 도구로 `SUPABASE_URL`과 `SUPABASE_SERVICE_ROLE_KEY`를 실행 환경에 주입합니다. 먼저 다음 드라이런을 실행합니다.

```bash
python scripts/export_global.py --format staging-batch --output reports/review-batch.json
python scripts/stage_global_batch.py reports/review-batch.json --report reports/batch-preview.jsonl
```

검토한 파일을 적용할 때에는 `stage_global_batch.py`에 `--apply`와 새 실행 로그 경로를 지정합니다. 같은 입력의 배치 UUID는 동일합니다. `draft / needs_review / is_verified=false`가 신규 기본값이고, 재검증 시 기존 검수 상태를 유지합니다. 공식 검증 값은 `official_verification_status`로 별도 보관합니다. 새로운 배치는 SQL 예외 시 전량 롤백되며, 로컬 실행 로그에 오류 유형을 보존합니다.

```sql
select batch_id, requested, mutated, recorded_at
from public.global_opportunity_ingest_batches
order by recorded_at desc limit 10;

select publication_status, review_status, is_verified, official_verification_status, count(*)
from public.global_opportunity_staging
group by 1, 2, 3, 4;

select official_key, count(*)
from public.global_opportunity_staging
group by official_key having count(*) > 1;
```

배치의 요청 수와 실제 변경 수를 비교합니다. 문제가 생기면 배치 로그의 키와 사전 스냅샷을 대조하고 승인된 스테이징 행만 별도로 복구합니다. 운영 적재 또는 게시 권한 변경은 이번 검증에서 실행하지 않았습니다.
