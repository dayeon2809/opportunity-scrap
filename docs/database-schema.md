# PostgreSQL 스키마와 키

```mermaid
erDiagram
  SOURCE_REGISTRY ||..o{ OPPORTUNITIES : "source 코드"
  OPPORTUNITIES ||--o{ RAW_SNAPSHOTS : "source, external_id FK"
  SOURCE_REGISTRY ||..o| GLOBAL_SOURCE_RUNS : "source 코드"
  OPPORTUNITIES ||..o{ GLOBAL_VALIDATION_RUNS : "감사 JSON에 출처 키 포함"
  GLOBAL_VALIDATION_RUNS ||..o{ GLOBAL_STAGE : "official_key와 감사 시각"
  GLOBAL_STAGE ||..o| CATALOG : "검수 후 명시적 투영"
```

점선 연결은 데이터 계약으로 연결하는 키입니다. 과거 출처와 감사의 참조는 느슨하게 연결했습니다. 원문 버전은 인벤토리 출처 키에 외래키로 연결합니다. 이전 전 길이·JSON 형태·시간대와 기존 출처 키를 검증합니다.

| 영역·테이블 | 키와 제약 | 인덱스 및 데이터 |
| --- | --- | --- |
| 인벤토리 `source_registry` | `source` PK | 기관, 공식 출처 여부, 수집 방식, URL, 활성 상태의 레지스트리 JSON |
| 인벤토리 `opportunities` | `(source, external_id)` PK, JSON 형태, 마지막 관측 시각 ≥ 최초 관측 시각 | 출처 상세·원시 JSON과 정규화 JSON, 출처 URL, 관측 시각, 오류 |
| 인벤토리 `raw_snapshots` | `(source, external_id, raw_hash, parser_version)` PK, 출처 키 FK | 원문 URL, SHA-256, 관측 시각, 파서 버전, 비공개 본문 JSON |
| 인벤토리 `daily_run_reports` | 실행 UUID PK, 종료 ≥ 시작 | 실행 시각 내림차순 인덱스, 일일 집계와 비용 JSON |
| 인벤토리 `global_source_runs` | `source` PK, 실패 수 음수 금지 | 최신 수집 상태, 연속 실패, 에러. 일별 상세 실행은 비공개 보고서에 저장 |
| 인벤토리 `global_validation_runs` | 감사 ID PK, 순서 키 고유 | 체크 시각·순서 DESC, 검증 상태·본문 해시·근거·품질 등급이 있는 감사 JSON |
| 인벤토리 `global_enrichments` | 내용 해시 PK | 한국어 가공 캐시 JSON |
| 인벤토리 `migration_batches` | 스냅샷 해시·테이블·배치 번호 PK | 이전 배치 처리 행과 삽입 행 |
| Supabase `global_opportunity_staging` | 출처 키 PK, `official_key` 고유 | 공식 검증, 운영 검수, 게시 초안, 요청 JSON. 기존 SQL과 RPC 재사용 |
| Supabase `global_opportunity_ingest_batches` | 배치 UUID PK | 입력 해시, 요청·실행 행 수, 실행 시각 |
| API `catalog` | UUID PK, 출처 키·공식 키 고유, 공개 조건 체크 | 최신·마감 부분 인덱스, 국가/자격/지원 B-tree, 장르·신청 단위·키워드 GIN |

시각은 변환 가능한 경우 `timestamptz`를 사용하며 원문 날짜·시간대 정밀도는 JSON 또는 별도 원문 날짜 필드에서 보존합니다. 종료·취소·날짜 미확인 호출의 공개 처리 조건은 뷰에 정의합니다. 현재 PostgreSQL은 원문 SHA-256과 관측 시각·파서 버전을 기록합니다. S3 분리 시에는 동일한 키에 객체 버전 ID를 추가합니다.
