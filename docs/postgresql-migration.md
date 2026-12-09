# SQLite에서 PostgreSQL 개발 DB로 이전

## 브랜치

`feature/postgresql-migration`은 해외 수집 PR #3의 최종 검증 커밋에서 분기합니다. 분기 SHA와 실행 결과는 [개발 기록](../DEVELOPMENT_LOG.md)에 남깁니다. 해외 수집 PR을 먼저 검수한 후 PostgreSQL 변경을 별도로 검수합니다. PR #3이 스쿼시 병합되는 경우에는 분기 기준을 사용해 PostgreSQL 변경 커밋만 새 `main` 위로 옮깁니다. 운영 전환은 스테이징 비교와 사용자 승인 이후의 별도 작업입니다.

## 전용 개발 환경

| 선택지 | 적용 방식 |
| --- | --- |
| 전용 PostgreSQL 17 바이너리 | Mac mini 검증에 사용. 별도 데이터 디렉터리와 소유자 전용 UNIX 소켓을 사용해 TCP 포트를 열지 않음 |
| Docker Compose | Docker가 설치된 환경에서 [전용 환경 파일](../postgres/compose.yml) 사용. 호스트 루프백 포트와 전용 볼륨 사용 |
| Homebrew 서비스 / 공유 DB | 이미 해당 서비스가 운영 중인 호스트에서는 데이터·포트·권한 분리를 확인한 뒤 대안으로 사용 |

전용 Compose 테스트에서는 환경에 `POPOK_DEV_POSTGRES_PASSWORD`를 설정하고 `docker compose -f postgres/compose.yml up -d`를 실행합니다. 기본 루프백 포트는 55437이며 충돌 시 `POPOK_DEV_POSTGRES_PORT`로 지정합니다. 종료에는 `docker compose -f postgres/compose.yml down`을 사용합니다. 데이터 볼륨을 보존합니다.

네이티브 설치에서는 별도 전용 데이터 경로에서 `initdb`를 실행합니다. `pg_ctl`의 서버 옵션에 `-c listen_addresses=''`와 사용자만 접근할 수 있는 전용 `unix_socket_directories`를 지정합니다. 관리자 역할로 `popok_opportunity_dev`를 생성하고 개발 클라이언트에는 개발 전용 DSN을 제공합니다. 중지는 `pg_ctl -D <전용-데이터-디렉터리> -m fast stop`입니다.

## 실행 순서

```bash
python -m pip install -r requirements-postgres.txt
python scripts/migrate_inventory.py data/opportunities.sqlite
python scripts/migrate_inventory.py data/opportunities.sqlite --backup data/opportunities-backup.sqlite --apply
DATABASE_BACKEND=postgresql python scripts/export_global.py --active-only --output reports/postgres-active.json
```

`--apply` 전 승인된 **개발 DB**의 `DATABASE_URL`을 환경에 설정합니다. SQLite는 읽기 전용으로 열고, 새 백업 경로에 일관된 SQLite 스냅샷을 만든 뒤 변환을 검증합니다. PostgreSQL 쓰기는 하나의 트랜잭션으로 보호하며 처리 단위별 원본 행 수·삽입 수·스냅샷 해시를 기록합니다. 원본 키와 JSON 의미를 보존합니다. 기존 PostgreSQL 키에 동일한 행이 있으면 건너뛰고 다른 데이터가 있으면 전체 이전을 롤백합니다. 재수집은 일반 수집기의 upsert 경로를 사용합니다.

한 호스트에서 SQLite 기본 동작을 유지할 수 있습니다. PostgreSQL 모드에 실패했을 때 수집을 로컬로 계속해야 하는 개발 실행에는 `DATABASE_FALLBACK=sqlite`를 설정할 수 있습니다. 프로세스 시작 시 선택한 저장 경로를 실행 전체에서 유지합니다. 폴백 중 얻은 레코드를 복구된 PostgreSQL에 자동 반영하는 기능은 별도 전환 범위입니다.


## 개발 검증 결과

Mac mini ARM64의 PostgreSQL 17.12에 SQLite 공고 257행(국내 44, 해외 213), 수집 상태 97행, 감사 스냅샷 11행을 전량 이전했습니다. 원문 스냅샷은 257행으로 보존됐고 두 번째 동일 이전의 삽입은 0행이었습니다. SQLite에서 내보낸 모집 중 공고 80건과 PostgreSQL 내보내기의 JSON 필드가 일치했습니다. Python 회귀 및 통합 테스트 33개에서 권한 거부, 공개 전 초안, 종료 공고, 중복 실행 잠금, 트랜잭션 롤백, 커서 페이지네이션과 동시 조회를 확인했습니다.

### 조회 실행 계획

임시 합성 테이블에서 각 쿼리를 8번 실행했습니다. 첫 회를 제외한 PostgreSQL 내부 실행 시간 중앙값이며 단위는 ms입니다. HTTP·네트워크 왕복 시간은 별도입니다.

| 합성 행 수 | 최신 | 마감 임박 | 국가·장르·작품·자격·지원 필터 | 키워드 |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.005 | 0.006 | 0.007 | 0.075 |
| 10,000 | 0.007 | 0.008 | 0.230 | 0.150 |
| 100,000 | 0.005 | 0.009 | 2.491 | 0.153 |

최신·마감은 부분 B-tree를 사용했고 복합 필터에는 국가·자격 B-tree와 장르 GIN이 사용됐습니다. 표본의 첫 25건 키워드 조회에서 옵티마이저는 순차 탐색을 선택했습니다. 전체 결과를 반환하는 검색이나 생산 트래픽의 성능 수치는 별도 측정이 필요합니다. 벤치마크 데이터는 세션 임시 테이블에만 생성됐습니다.
