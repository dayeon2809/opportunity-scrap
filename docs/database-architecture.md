# 공고 데이터 계층

수집기와 정규화기는 기존 Python 로직을 공유합니다. SQLite와 PostgreSQL 어댑터는 수집 인벤토리, 최신 수집처 상태, 감사 스냅샷, 가공 캐시를 저장합니다. Supabase 어댑터는 검증된 공고의 검수용 투입을 담당합니다. 국내 수집의 기존 명시적 Supabase 쓰기 경로와 해외 스테이징 RPC를 유지합니다.

```mermaid
flowchart LR
    Sources["공식 목록·원문"] --> Collect["수집·정규화·중복 제거"]
    Collect --> Inventory["SQLite 또는 전용 PostgreSQL 인벤토리"]
    Inventory --> Audit["공식 원문·자격·신청 경로 감사"]
    Audit --> Export["버전이 있는 검증 레코드"]
    Export --> Stage["Supabase 검수 스테이징"]
    Export --> Preview["격리 PostgreSQL API 모델"]
    Preview --> Review["검수와 별도 게시 승인"]
    Review --> API["웹·앱용 읽기 API"]
```

| 설정 | 수집 인벤토리 | 적재 계약 |
| --- | --- | --- |
| `DATABASE_BACKEND=sqlite` | `SQLITE_PATH` | 로컬 감사·내보내기 |
| `DATABASE_BACKEND=postgresql` | `DATABASE_URL`의 `opportunity_inventory` 스키마 | 같은 계약을 읽는 감사·내보내기 |
| `DATABASE_BACKEND=supabase` | SQLite에 원문·출처 상태 보관 | 승인을 전제로 별도 배치 RPC 사용 |

PostgreSQL 모드에서는 DB advisory lock으로 동일 개발 DB의 일일 실행이 겹치지 않게 합니다. 수집 호스트와 저장 대상 간 연결 문제가 발생했을 때는 한 실행 안에서 저장소를 전환하지 않습니다. 운영 배포 시 일일 실행 소유자를 한 스케줄러에 지정합니다.

원문은 인벤토리의 비공개 영역에 보관하고, 공개 읽기에는 적법하고 검수된 파생 필드만 투영합니다. 원문 스냅샷·해시·파서 태그는 PostgreSQL의 비공개 스키마에 기록합니다. 장기 클라우드 저장을 할 때에는 S3의 제한된 영역을 사용합니다. 원문 복제와 보존 기간은 공급처별 권리 및 계약 검토에 따라 결정합니다.
