# 개발 기록

## 2026-12-08 KST · PostgreSQL 개발 브랜치와 AWS 설계

- `feature/postgresql-migration`을 Draft PR #3의 검증 커밋 `bebc71647c1e263b405d5b50ee165e9a0fbfb124`에서 분기했습니다. [분기 기준](https://github.com/dayeon2809/opportunity-scrap/commit/bebc71647c1e263b405d5b50ee165e9a0fbfb124)
- SQLite, PostgreSQL 인벤토리와 Supabase 명시적 스테이징 어댑터를 구성했습니다. 전용 UNIX 소켓의 PostgreSQL 17.12에서 국내 44행과 해외 213행, 수집 상태 97행, 감사 스냅샷 11행을 이전했고 원문 버전을 257행 보존했습니다. 재실행 신규 0행, 모집 중 80건의 양쪽 내보내기 일치를 확인했습니다.
- Python 회귀·통합 33개와 로컬 API 검증을 수행했습니다. 합성 1천·1만·10만 건 실행 계획과 측정값을 [이전 문서](docs/postgresql-migration.md)에 기록했습니다.
- POPOK 공개·관리 API 계약, 읽기 전용 Supabase 의존성 감사, 서울 리전 RDS 설계와 비용 추정, 운영 전환·복구 계획을 추가했습니다. 운영 DB·AWS 리소스·사용자 서비스·스케줄에는 적용하지 않았습니다.

## 2026-12-08 KST · 해외 공고 생산 준비와 자격 재검증

- Draft PR #3의 `baddc09` 이후에 공식 목록 탐색, 별도 요강 근거 확인, 신청 제한 사유, 품질 A–D, 지원 금액·여부 및 작품 조건을 구조화했습니다.
- 공식 모집 중 80건, 한국 예술가 지원 가능 30건, 작품 단위 45건, 경제적 지원 24건, 정상 수집처 87곳을 확인했습니다. [최신 실측과 공식 링크](docs/global-production-readiness-2026-12-08.md)
- 일일 보고에 신설·변경·마감·취소·HTTP 410 삭제·지원 가능·검수 대기·실행 시간·비용을 추가했습니다. 실제 실행에서 실패 재시도 후 Funarte 부분 실패가 남아 해당 어댑터를 비활성화했습니다.
- Python 자동 테스트 30개 및 격리 스테이징 80건을 검증했습니다. 배치별 로그와 공개 승인 분리를 추가했고 운영 쓰기·스케줄 변경은 없습니다.


## 2026-12-08 KST · GitHub 동기화와 해외 공고 확장

- 로컬 `0f64638` 이후의 글로벌 수집과 감사 작업을 `feature/global-opportunities`에 공개용 작성자 정보로 동기화했습니다. 원격 `main`과 기관별 수집·마감 점검 브랜치를 비교했습니다. GitHub에서 `main`에 PR을 필수로 설정하고 강제 푸시·삭제를 차단했습니다. [GitHub PR #3](https://github.com/dayeon2809/opportunity-scrap/pull/3)
- 공식 수집처 20곳을 추가했습니다. 국내는 보관 33건과 이번 수집의 유효 모집 중 28건, 해외는 고유 인벤토리 154건과 공식 모집 중 60건을 확인했습니다. [최종 집계와 공식 링크](docs/global-expansion-2026-12-08.md)
- 해외 감사에 한국어 제목·요약, 도시·장르, 제작비와 작품 조건을 확장했습니다. 이전 스냅샷 대비 원문의 해시나 마감·신청 경로·검증 상태 변경을 일일 리포트에 기록합니다.
- GitHub Actions는 PR과 수동 테스트만 실행합니다. 수집 DB와 원문 로그는 로컬에 보관합니다. 사용자 Cron과 뉴스레터 LaunchAgent를 확인했고 운영 스케줄은 적용하지 않았습니다.
- Python 테스트 27개, 워크플로 정적 검사, 실수집 일일 실행, 격리 PostgreSQL 배치 60건 및 재실행 0건을 확인했습니다. 운영 Supabase 쓰기 0건입니다.

## 2026-12-08 KST · 글로벌 공고 검증과 적재 준비

기준 커밋 `0f64638`, 로컬 감사 구현 `183ec3c`.

### 구현과 의사결정

- 기존 SQLite의 해외 공고 79건을 모두 다시 검사했습니다. 공식 원문과 신청 링크는 각각 상태를 저장했습니다. 공고의 현재 모집 상태 및 자격·지원·작품 조건은 확인한 근거와 함께 별도 SQLite 감사 스냅샷에 보관합니다.
- 공개 HTML과 PDF를 수집하는 기존 경로에 공연·공동제작·XR 우선 소스 10곳을 적용했습니다. 이미 On the Move로 수집했던 사도섬 공고는 공식 주최기관 출처와 묶였습니다.
- 작품 장르, 형식, 길이, 인원, 기술 조건, 초연·투어 요건, 한국 지원 가능성과 근거, 지원액, 여행·숙박 지원, 신청비를 기준 필드로 구조화했습니다. 트랙별 수치가 다른 경우 옵션으로 남기고, 확인되지 않은 값은 `null` 또는 `unknown`으로 기록합니다.
- POPOK의 공개 기회 기능 브랜치에서 출처 허용 값과 공개 정책을 확인했습니다. 해외 적재에는 별도 스테이징 테이블을 마련했습니다. 국내 테이블을 대상으로 한 기존 직접 적재 제안은 개발 기록으로 보관합니다. [필드 매핑과 복구 계획](docs/global-staging.md)
- opportunity-scrap 전용 버전 1 JSON Schema와 로컬 SQLite 내보내기 명령을 추가했습니다. [JSON Schema](schemas/global-opportunities.v1.schema.json)

### 전후 공고 건수

| 항목 | 12월 7일 기준 | 12월 8일 최종 |
| --- | ---: | ---: |
| 국내 SQLite 출처 행 | 20 | 20 |
| 해외 SQLite 출처 행 | 81 | 91 |
| 해외 인벤토리 중복 제거 | 79 | 88 |
| 공식 원문 확인된 고유 모집 중 공고 | 24 | 37 |

기존 79건을 재검사했을 때 공식 원문 59건을 확인했습니다. 최종 감사 88건에서는 공식 원문 68건을 확인했습니다. 공식 원문과 회차가 같은 행을 내보내기 단계에서 합친 결과는 65건입니다. 이 중 모집 중 37건의 한국 지원 상태는 가능 12건, 조건부 2건, 제한 2건, 미확인 21건입니다.

모집 중 고유 공고 중 작품 단위 제출 14건, 여행 지원 3건, 숙박 지원 9건, 공연료 지원 1건을 확인했습니다. 항공료를 명시적으로 확인한 공고는 0건입니다. 신청 링크를 읽을 수 있는 모집 중 공고는 9건이었고, 링크가 제한된 공고는 15건이었습니다. [실행 결과 집계](docs/archive/2026-12-08-execution.json)

### 우선 소스 수집 사례

| 출처 | 확인한 공고 조건 | 공식 원문 |
| --- | --- | --- |
| PRISMA, 파나마 | 완성 공연 20–60분, 숙박과 공연료 지원, 공연료 상한은 4인 이상 작품 기준 | [공식 공모 PDF](https://freight.cargo.site/m/R3162891580689822697206769725524/PRISMA_2027_International_Open_Call.pdf) |
| Dance House Lefkosia, 키프로스 | 실내 20–40분, 정원 10–25분. 국제 프로젝트 여행·숙박 지원 | [On Bodies 공고](https://dancehouselefkosia.com/blog/on-bodies-festival-2027-open-call/) |
| gnration·Teatro das Figuras, 포르투갈 | 예술기술 공동제작 €10,000 지원과 초연 조건 | [Binário 공고](https://www.gnration.pt/en/event/2026/binario-opencall/?noredirect=en_US) |
| FFT Düsseldorf, 독일 | 연구 기반 공연 레지던시와 최대 €2,000의 여행·숙박 예산 | [ENACT 공고](https://www.fft-duesseldorf.de/series-festivals/enact-en) |
| Taiwan Contemporary Culture Lab, 대만 | 국적 제한 없음, 최소 10분 돔 작품, 신작·기존작별 지급액 | [Future Vision Lab 공모 PDF](https://open-call.clab.org.tw/template/fvl-2027/assets/docs/guideline-en.pdf) |
| Sado Island Galaxy Art Festival, 일본 | 국제 설치·공연 공모, 신청비 JPY 1,500, 한·일 시각 12월 22일 17:00 | [사도섬 공고](https://sado-art.com/en/news/4499/) |
| CURRENTS New Media, 미국 | 미디어아트·기술 페스티벌 공고, 한국 시각 12월 9일 15:59 마감 | [CURRENTS 공고](https://currentsnewmedia.org/artist-submission-form-2027/) |
| FIVARS, 미국 개최 | XR·몰입형 스토리텔링 출품, 2027년 1월 24일 연장 마감 | [FIVARS 공고](https://fivars.net/) |
| IN SITU, 프랑스 기관 | 공공 공간 개발작, 이전 초연·투어 이력이 없는 프로젝트 | [IN SITU 공고](https://www.in-situ.info/open-call-3) |
| DocsBarcelona, 스페인 | XR·인터랙티브 논픽션 프로젝트 피치, 2027년 1월 20일 23:59 CET | [Forum XPND 규정](https://docsbarcelona.com/wp-content/uploads/Forum-XPND-2027_v1.pdf) |

### 실패 사례와 남은 문제

- MBZUAI는 robots.txt 조회가 HTTP 403으로 실패했습니다. PRISMA 지원 양식은 인증을 요구했고, On Bodies와 FIVARS는 신청 사이트의 robots.txt 확인 단계에서 제한됐습니다.
- ENACT는 공식 공모 PDF를 읽었지만 신청 링크가 HTTP 404를 반환했습니다. DocsBarcelona Forum XPND는 공모 PDF에서 개별 신청 링크를 분리하지 못했습니다.
- 대만 Future Vision Lab은 공식 접수 페이지에 도달했습니다. 로그인, 입력 및 실제 제출 검증은 이번 실행 범위에서 제외했습니다.
- 공고 단위로 남은 공식 원문 미확인 20건과 모집 중 고유 공고의 한국 자격 미확인 21건은 원문 추가 확인이 필요합니다.

### 실제 테스트와 다음 계획

- Python 테스트 22개 통과. 기존 국내 SQLite 20행은 기준본과 동일한 것을 행 단위로 확인했습니다. 워크플로 정적 검사도 통과했습니다.
- POPOK 기회 브랜치의 SQL을 격리 PostgreSQL에 적용하고 새 스테이징 마이그레이션을 두 번 적용했습니다. 실제 감사 결과로 65건을 적재했고 동일 배치 재실행에서 신규 적재는 0건이었습니다. 접근 권한, 오래된 갱신 제외, 기존 검수 상태 유지, 키 충돌 시 배치 롤백, 기존 국내 행 보존을 확인했습니다.
- 다음 개발은 폼 접근 제한과 모집 상태 상충 항목 재검토, 공식 공고의 회차별 수집 확대, 추가 증거가 있는 공고의 자격 보강 순으로 이어갑니다. 실제 운영 스키마 대조와 스테이징 적용은 별도 승인 이후 진행합니다.
- 공개 요약과 실행 화면에는 집계, 기관명, 구현 커밋만 표시합니다. [공개용 개발 요약](docs/archive/2026-12-08-public-summary.md) · [실행 스크린샷](docs/archive/2026-12-08-execution.png)

### POPOK GLOBAL V2 개발 조회 계약

PostgreSQL의 최근 공식 원문 검증 결과를 승인된 리뷰어만 조회할 수 있게 하고, 공개 API에는 기존 검수와 공개 정책을 통과한 해외 공고만 노출합니다. 먼저 개발 DB에만 `postgres/api_global.sql`을 적용합니다. 기존 국내 행, 공고 ID, 검수 상태 및 원본 SQLite를 보존합니다. [조회 계약](docs/production-api.md)

2026-12-08 KST. 기존 해외 모집 중 고유 공고 80건을 재검증하고 호주 Culture Focus와 브라질 OSPA 공식 수집처 2곳을 추가했습니다. 중복 제거 후 모집 중 82건, 한국 예술가 지원 가능 32건과 조건부 13건, 작품 지원 46건, 경제적 지원 25건, 한국어 제목·요약 82건, 실수집을 확인한 등록 수집처 89곳입니다. 운영에는 자료를 적재하지 않았습니다.


## 2026-12-12 통합 조회와 수집 보고

- Office와 CMS 관리자 조회가 사용하는 뷰는 `content.performances`, `content.opportunities_domestic`, `content.opportunities_global`, `content.count_check`이다. 운영 원본 테이블을 복사하지 않는다.
- `check_domestic.py`는 기존 검수 상태와 검증 플래그를 보존한다. 후보끼리 중복되거나 마감된 자료는 공개 대상에서 제외한다. 기본 실행은 읽기 전용이고, 명시적 적용은 이전 상태를 별도 보관한다.
- 독립 GLOBAL 수집 실행은 기본적으로 `reports/global-run-<UTC 실행시각>.json`을 남긴다. 날짜별 운영 요약과 실패 재시도는 기존 `scripts/run_daily.py`를 사용한다.
- 12월 12일 파일에 남은 활성 출처 90곳의 결과는 수집 89곳, 정상 빈 목록 1곳이었다. 저장된 99곳의 마지막 결과에는 6곳의 과거 실패와 1곳의 부분 성공이 포함된다. 두 집계의 대상이 다르다.
- 과거 실패 중 Animator, JIFF, MIFF는 상세 모집 내용 확인 실패였고, CircusDance는 목록에서 모집 항목 또는 명시적 빈 상태를 확정하지 못했다. BACC PAP는 robots 파일의 403, Circada는 robots 접근 제한이었다. 이 여섯 곳은 현재 비활성이며 정상으로 재분류하지 않았다.
