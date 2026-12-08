# opportunity-scrap

POPOK에 공급할 국내 예술 공고와 해외 페스티벌, 공연, 공동제작, 레지던시 등을 수집하는 Python 파이프라인입니다.

2026-12-08 10:20 KST 기준으로 국내 33건을 보관하고 해외 고유 공고 154건을 검토했습니다. 해외 고유 공식 모집 중 공고는 60건이며 한국 예술가 지원 가능 19건, 조건부 6건입니다. 해외 수집처 58곳에서 공고를 가져왔습니다. [실수집 결과와 공고 링크](docs/global-expansion-2026-12-08.md)

2026-12-08 11:02 KST 기준 공식 모집 중 해외 공고는 80건이며, 87개 해외 출처에서 정상 수집했습니다. 한국 예술가 지원 가능 30건과 조건부 13건을 확인했습니다. [최신 실수집 결과와 대표 공고](docs/global-production-readiness-2026-12-08.md)

## 설치와 실행

Python 3.11 환경에서 설치합니다.

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

기본 실행은 dry-run입니다. 원문과 정규화 결과를 SQLite에 보관하고, Supabase 연결 정보가 있으면 반영 계획도 조회합니다.

```bash
python scripts/update_opportunities.py --source all --limit 12
python scripts/update_opportunities.py --source domestic --limit 10
python scripts/update_opportunities.py --source global --country JP --max-pages 2
python scripts/update_opportunities.py --source georgetown --dry-run
python scripts/update_opportunities.py --source global --status-only
python scripts/update_opportunities.py --source all --retry-failed
python scripts/update_opportunities.py --list-sources
```

`--country`는 등록 기관의 국가를 기준으로 선택합니다. 주최기관과 개최지가 다른 경우가 있어 공고 자체의 장소는 해외 상세 정보에서 확인합니다. `--output reports/collection.json`을 붙이면 실행 보고서를 파일에도 남깁니다.

기존 OpenAI 키를 `.env`의 `OPENAI_API_KEY`에 넣으면 한국어 번역과 사실 추출을 켤 수 있습니다. `--enrichment-limit`은 한 실행에서 새로 호출할 수 있는 최대 건수입니다. 성공한 가공 결과는 원문과 모델 설정의 해시를 기준으로 재사용합니다.

```bash
python scripts/update_opportunities.py --source global --enrich --enrichment-limit 30
```

## 일일 수집과 점검

```bash
python scripts/run_daily.py --max-pages 2 --limit 24 --workers 4
```

국내와 해외를 수집하고 실패 소스를 한 차례 다시 실행합니다. 저장된 해외 공고의 공식 원문과 신청 상태를 재검증한 뒤, 일일 요약과 변경 목록을 `reports/daily/`에 남깁니다. 작업은 같은 SQLite를 대상으로 동시에 실행되지 않으며, 실행이 끝나면 `latest.json`을 교체합니다. [운영 실행 및 충돌 점검](docs/global-pipeline.md#일일-운영)

## 로컬 SQLite

기본 저장 경로는 `data/opportunities.sqlite`입니다. 다른 파일을 쓰려면 `.env`의 `SQLITE_PATH`를 설정합니다. `opportunities` 테이블은 출처별 원본과 정규화 결과를 보관하고, 해외 수집 보고서는 여러 출처에 올라온 같은 공고를 한 건으로 집계합니다. SQLite 본체·저널과 원문 보고서는 Git 추적 대상에서 제외됩니다.

```bash
sqlite3 data/opportunities.sqlite 'SELECT source, count(*) AS collected FROM opportunities GROUP BY source;'
```

## 수집 출처와 소스 ID

`--source`에 아래 ID를 지정하면 해당 출처만 수집합니다. 국내 파서는 [아트누리](crawlers/artnuri.py)와 [아트모아](crawlers/artmore.py)에 있습니다. 해외 공고는 [해외 어댑터](crawlers/global_sources.py)가 [소스 레지스트리](config/global_sources.json)의 URL과 파싱 설정을 읽어 수집합니다.

| 국가 | 출처 | 소스 ID | 수집 방식 |
| --- | --- | --- | --- |
| KR | [아트누리](https://www.artnuri.or.kr/crawler/info/search.do?key=2301170002) | `artnuri` | HTML 목록·상세 |
| KR | [아트모아](https://artmore.kr/sub/recruit/search_list.do) | `artmore` | HTML 목록·상세 |
| AT | [Ars Electronica](https://ars.electronica.art/news/en/opencalls/) | `ars` | HTML 목록·상세 |
| AT | [ART CIRCLE](https://artcircle.at/files/artcircle/Uploads/Downloads/OPEN%20CALL%20AC%20Wolfgangsee%202027.pdf) | `artcircle` | 공개 PDF |
| AT | [ImPulsTanz](https://www.lifelongburning.eu/danceweb/application-information) | `impulstanz` | HTML 상세 |
| AU | [Australian Performing Arts Market](https://apam.org.au/applications/) | `apam` | HTML 상세 |
| AU | [Arts House Melbourne](https://www.artshouse.com.au/artist-opportunities/) | `artshouse` | HTML 목록·상세 |
| AU | [Creative Australia](https://www.creative.gov.au/investments-opportunities) | `creative_au` | HTML 목록·상세 |
| AU | [Res Artis](https://resartis.org/open-calls/) | `resartis` | HTML 목록·상세 |
| BE | [European Festivals Association](https://www.efa-aef.eu/en/news/) | `efa` | HTML 목록·상세 |
| BE | [On the Move](https://on-the-move.org/news/deadlines) | `otm` | HTML 목록·상세 |
| CA | [L’Écart](https://lecart.org/wp-content/uploads/2026/11/english_call_for_proposals2728.pdf) | `ecart` | 공개 PDF |
| CA | [FIVARS](https://fivars.net/) | `fivars` | HTML 상세 |
| CO | [R.A.R.O. Bogotá](https://www.esraro.com/bogota) | `raro` | HTML 상세 |
| CY | [Dance House Lefkosia](https://dancehouselefkosia.com/blog/on-bodies-festival-2027-open-call/) | `on_bodies` | HTML 상세 |
| DE | [European Media Art Platform](https://ars.electronica.art/europe/en/emap/) | `emap` | HTML 상세 |
| DE | [FFT Düsseldorf](https://www.fft-duesseldorf.de/files/Enact_OpenCall_en_accessible.pdf) | `enact` | 공개 PDF |
| DE | [Frankfurt LAB](https://frankfurt-lab.de/wp-content/uploads/2026/10/Open-Call_Frankfurt-Moves_EN_2027.pdf) | `frankfurt_lab` | 공개 PDF |
| DE | [PACT Zollverein](https://www.pact-zollverein.de/en/artists-centre/residencies) | `pact` | HTML 상세 |
| DE | [ZKM](https://zkm.de/en/open-calls) | `zkm` | HTML 목록·상세 |
| ES | [DocsBarcelona](https://docsbarcelona.com/wp-content/uploads/Forum-XPND-2027_v1.pdf) | `docsbarcelona_xpnd` | 공개 PDF |
| FI | [Artists at Risk](https://artistsatrisk.org/apply/) | `artistsatrisk` | HTML 상세 |
| FI | [HIAP](https://www.hiap.fi/open-calls/) | `helsinki` | HTML 목록·상세 |
| FI | [Kuopio Dance Festival](https://kuopiodancefestival.fi/en/open-call-international-performance-proposals-for-gala-2027-2/) | `kuopio` | HTML 상세 |
| FR | [IN SITU / Lieux Publics](https://www.in-situ.info/open-call-3) | `insitu` | HTML 상세 |
| GB | [Aerowaves](https://aerowaves.org/artists/how-to-apply/) | `aerowaves` | HTML 상세 |
| GB | [Magpie](https://magpie.cool/open-calls/residencies) | `magpie` | HTML 목록·상세 |
| JP | [Kyoto Art Center](https://www.kac.or.jp/en/open_call/) | `kyoto_art_center` | HTML 목록·상세 |
| JP | [Sado Island Galaxy Art Festival](https://sado-art.com/en/news/4499/) | `sado` | HTML 상세 |
| JP | [Tokyo Arts and Space](https://www.tokyoartsandspace.jp/en/archive/application/) | `tokas` | HTML 목록·상세 |
| MX | [Fundación Casa Wabi](https://casawabi.org/events/fundacion-casa-wabi-x-artreview-open-call-premio-de-residencia/) | `casawabi` | HTML 상세 |
| MY | [George Town World Heritage Incorporated](https://gtwhi.com.my/wp-content/uploads/2026/11/CALL-FOR-PROPOSALS_-GEORGE-TOWN-FESTIVAL-2027-PROGRAMMING-2.pdf) | `georgetown` | 공개 PDF |
| NG | [Guest Artists Space Foundation](https://www.guestartistsspace.com/News/open-call-gas-international-research-and-creative-residency-open-call-2027-28) | `gas` | HTML 상세 |
| PA | [Fundación Prisma Danza](https://freight.cargo.site/m/R3162891580689822697206769725524/PRISMA_2027_International_Open_Call.pdf) | `prisma` | 공개 PDF |
| PT | [gnration and Teatro das Figuras](https://www.gnration.pt/en/event/2026/binario-opencall/?noredirect=en_US) | `binario` | HTML 상세 |
| SG | [Esplanade](https://www.esplanade.com/learn/creative-development/mentorships-and-artist-development/artist-development-platforms/contemporary-performing-arts-research-residency) | `esplanade` | HTML 상세 |
| TW | [Taiwan Contemporary Culture Lab](https://open-call.clab.org.tw/template/fvl-2027/assets/docs/guideline-en.pdf) | `future_vision` | 공개 PDF |
| US | [CURRENTS New Media](https://currentsnewmedia.org/artist-submission-form-2027/) | `currents` | HTML 상세 |
| US | [Haystack Mountain School of Crafts](https://www.haystack-mtn.org/open-studio-residency) | `haystack` | HTML 상세 |
| US | [International Society for the Performing Arts](https://www.ispa.org/page/pitch) | `ispa` | HTML 상세 |
| ZA | [Artist in Residence South Africa](https://artistinresidence.co.za/wp-content/uploads/2026/11/2027-Tankwa-Artscape-Residency-Application-Process.pdf) | `tankwa` | 공개 PDF |

신규 소스와 지역별 실제 실행 결과는 [최신 실수집 보고서](docs/global-expansion-2026-12-08.md)에 있습니다. 전체 후보 및 검증 상태는 [소스 레지스트리](config/global_sources.json) 또는 `--list-sources`에서 확인할 수 있습니다.

## 해외 공고 검증과 JSON 내보내기

```bash
python scripts/validate_global.py --output reports/global-audit.json
python scripts/export_global.py --active-only --output reports/global-active.json
python scripts/export_global.py --format staging-plan --output reports/global-staging-plan.json
```

검증 결과는 SQLite에 별도 스냅샷으로 보관합니다. 원문, 신청 링크, 지원 자격, 마감과 작품 조건을 확인할 수 있습니다. 내보내기는 로컬 감사 스냅샷을 읽으며 [JSON Schema](schemas/global-opportunities.v1.schema.json)를 따릅니다. `--audit-id`로 이전 스냅샷을 읽을 수 있습니다.

## Supabase 적재 준비

POPOK의 기존 `opportunities` 테이블은 국내 수집 소스와 수동 입력을 수용합니다. 수집 명령의 `--apply`는 그 국내 적재 경로에 적용됩니다. 해외 공고는 별도 스테이징 계약으로 준비합니다. 가동 승인 전에는 로컬 dry-run과 배치 파일로 확인합니다. 스테이징 계획과 배치에는 내보내기 시점에 모집 중인 공식 고유 공고가 포함됩니다.

```bash
python scripts/export_global.py --format staging-batch --output reports/global-staging-batch.json
```

[필드 매핑과 마이그레이션·복구 계획](docs/global-staging.md)에서 계약, 저장 보호 조건과 격리 테스트 방법을 확인할 수 있습니다.

## 기술 문서와 테스트

- [소스 레지스트리](config/global_sources.json)에는 해외 후보 기관의 URL, 국가, 어댑터, 활성화 여부와 검증 근거가 있습니다. 국내 소스 ID는 `artnuri`, `artmore`입니다.
- [글로벌 파이프라인 기술 문서](docs/global-pipeline.md)에는 스키마, 상태 판정, 요청 정책, 운영 방법이 있습니다.
- [개발 기록](DEVELOPMENT_LOG.md)에는 전수 검증, 우선 출처, 전후 결과와 공개 아카이브가 있습니다.
- [2026-12-07 실수집 보고서](docs/global-validation-2026-12-07.md)에서 국가별 수집 성공 소스와 실제 공고 링크를 확인할 수 있습니다.

```bash
python -m unittest discover -s tests -v
```


## PostgreSQL 전환 개발

전용 브랜치에서 SQLite·PostgreSQL 어댑터, Supabase 스테이징 호환, 스냅샷 이전, API 계약과 AWS 운영 계획을 관리합니다. [로컬 이전 및 개발 실행](docs/postgresql-migration.md) · [OpenAPI와 API 권한](docs/production-api.md) · [AWS 설계](docs/aws-migration-plan.md) · [운영비 추정](docs/infrastructure-cost-estimate.md)

## POPOK GLOBAL V2 검증

2026년 12월 8일 KST 기준, 공식 원문에 근거한 모집 중 해외 고유 공고 82건과 정상 수집처 89곳을 확보했습니다. 신규 2곳은 호주 [Culture Focus](https://www.culturefocus.com.au/down-the-lane-residency-2027)와 브라질 [OSPA](https://ospa.rs.gov.br/1-premio-internacional-de-composicao-ospa-banrisul)입니다. 기존 SQLite와 국내 자료는 격리 복사본을 사용했습니다. [PostgreSQL 검수 조회 계약](docs/production-api.md)
