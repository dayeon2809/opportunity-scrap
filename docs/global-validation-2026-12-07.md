# 글로벌 예술 공고 실수집 검증

2026-12-07 KST 기준. 공개 웹사이트를 대상으로 소스당 최대 12건을 수집하고 임시 SQLite에 저장했습니다. 해외 후보 94개 중 최초 공개 URL·robots.txt 점검 결과가 있는 후보는 84개입니다. 최종 실행에서는 29개 어댑터 중 28개에서 공고를 수집했고, HIAP는 현재 공고 없음이 확인됐습니다.

| 항목 | 검증 결과 |
| --- | ---: |
| 국내 유효·모집 중 공고 | 20건 |
| 해외 상세 수집 / 교차 출처 중복 제거 후 | 81건 / 79건 |
| 해외 활성 상태 후보 / 공식 원문 확인된 활성 공고 | 37건 / 24건 |
| 공식 원문 확인된 활성 공고 중 지원 링크 접속 확인 | 5건 |
| 공식 원문 확인된 활성 공고 중 한국 지원 가능 / 조건부 | 6건 / 1건 |
| 공식 원문 확인된 활성 공고 중 작품 단위 지원 가능 | 4건 |
| 공식 원문 확인된 활성 공고 중 항공료 / 숙박 / 둘 다 지원 | 0건 / 5건 / 0건 |

국내 표본 20건은 아트누리 10건과 아트모아 10건입니다. 해외 상태는 `open` 24건, `closing_soon` 12건, `rolling` 1건, `upcoming` 1건, `closed` 12건, `cancelled` 0건, `unknown` 29건입니다. 전체 회차에서 공식 원문 확인이 필요한 후보 30건은 SQLite 검토 대상으로 남았습니다.

공식 원문을 확인한 활성 공고의 유형은 공연 작품 모집 2건, 지원금 7건, 페스티벌 공모 1건, 레지던시 11건, 예술상·경연 3건입니다. 행사 주최 측이 일반 교통비만 명시한 경우 항공료에는 포함하지 않았습니다.

## 국가별 수집 소스

| 등록 국가 | 기관과 소스 ID |
| --- | --- |
| AT | ImPulsTanz (`impulstanz`), Ars Electronica (`ars`), ART CIRCLE (`artcircle`) |
| AU | Res Artis (`resartis`), Creative Australia (`creative_au`), Australian Performing Arts Market (`apam`), Arts House Melbourne (`artshouse`) |
| BE | On the Move (`otm`), European Festivals Association (`efa`) |
| CA | L’Écart (`ecart`) |
| CO | R.A.R.O. Bogotá (`raro`) |
| DE | PACT Zollverein (`pact`), European Media Art Platform (`emap`), Frankfurt LAB (`frankfurt_lab`), ZKM (`zkm`) |
| FI | HIAP (`helsinki`, 공고 0건), Artists at Risk (`artistsatrisk`), Kuopio Dance Festival (`kuopio`) |
| GB | Aerowaves (`aerowaves`), Magpie (`magpie`) |
| JP | Tokyo Arts and Space (`tokas`), Kyoto Art Center (`kyoto_art_center`) |
| MX | Fundación Casa Wabi (`casawabi`) |
| MY | George Town World Heritage Incorporated (`georgetown`) |
| NG | Guest Artists Space Foundation (`gas`) |
| SG | Esplanade (`esplanade`) |
| US | International Society for the Performing Arts (`ispa`), Haystack Mountain School of Crafts (`haystack`) |
| ZA | Artist in Residence South Africa (`tankwa`) |

## 실제 해외 공고 10건

| 공고 | 원문 마감일 | 한국 지원 | 공식 원문 |
| --- | --- | --- | --- |
| George Town Festival 2027 프로그램 제안 | 2026-12-31 | 가능 | [주최기관 공모 PDF](https://gtwhi.com.my/wp-content/uploads/2026/11/CALL-FOR-PROPOSALS_-GEORGE-TOWN-FESTIVAL-2027-PROGRAMMING-2.pdf) |
| Kuopio Dance Festival 2027 갈라 공연 작품 모집 | 2027-01-15 | 가능 | [공식 공모](https://kuopiodancefestival.fi/en/open-call-international-performance-proposals-for-gala-2027-2/) |
| Frankfurt Moves! 국제 공연예술 레지던시 | 2026-12-07, KST 12-08 07:59 | 조건부 | [공식 공모 PDF](https://frankfurt-lab.de/wp-content/uploads/2026/10/Open-Call_Frankfurt-Moves_EN_2027.pdf) |
| L’Écart 2027–2028 공연·전시 기획 공모 | 2026-12-17 | 미확인 | [공식 공모 PDF](https://lecart.org/wp-content/uploads/2026/11/english_call_for_proposals2728.pdf) |
| ZKM 하이브리드 지능과 생명 시스템 레지던시 | 2026-12-11, KST 12-12 07:59 | 미확인 | [공식 공모](https://zkm.de/en/open-call-hybrid-intelligence-and-living-systems) |
| Haystack Open Studio Residency | 2026-12-09, KST 12-10 13:59 | 가능 | [공식 공모](https://www.haystack-mtn.org/open-studio-residency) |
| R.A.R.O. Bogotá 제6회 레지던시 | 2026-12-11 | 가능 | [공식 공모](https://www.esraro.com/bogota) |
| Tankwa Artscape Residency 2027 | 2026-12-15 | 미확인 | [공식 공모 PDF](https://artistinresidence.co.za/wp-content/uploads/2026/11/2027-Tankwa-Artscape-Residency-Application-Process.pdf) |
| G.A.S. 국제 연구·창작 레지던시 2027–28 | 2027-01-03 | 가능 | [공식 공모](https://www.guestartistsspace.com/News/open-call-gas-international-research-and-creative-residency-open-call-2027-28) |
| Arts House CultureLAB 2027–28 | 2027-01-18, KST 13:00 | 미확인 | [공식 공모](https://www.artshouse.com.au/artist-opportunities/culturelab/) |

George Town Festival의 HTML 안내와 공식 PDF, Kuopio Dance Festival의 기관 수집 공고와 On the Move 경유 공고가 각각 한 건으로 합쳐졌습니다. Kuopio 공고에서 8–20분 공연 조건과 투어 가능 여부, Frankfurt 공고에서 지원자의 교육 지역 조건을 확인했습니다. 표의 한글 설명은 보고서 작성 시 붙였으며 자동 번역 필드는 이번 실행에서 비어 있습니다.

## 실패와 접근 제한

- Cove Park는 robots.txt 확인에서 HTTP 403이 발생했고, Asia New Zealand Foundation은 공고 본문을 분리하지 못해 후보 상태로 남겼습니다.
- TransArtists, ArtRabbit, Banff Centre, Sharjah Art Foundation은 사업 목적 이용 또는 원문 저장을 제한하는 약관을 확인해 정기 수집 대상에서 제외했습니다. [TransArtists](https://www.transartists.org/en/colophon-ta) · [ArtRabbit](https://www.artrabbit.com/about/terms) · [Banff Centre](https://www.banffcentre.ca/policies-procedures/website-terms-conditions) · [Sharjah Art Foundation](https://www.sharjahart.org/en/info/terms-and-conditions/)
- Creative Australia와 Esplanade의 일부 신청처는 robots.txt에서 거부됐습니다. Artists at Risk 신청 양식은 HTTP 401, R.A.R.O. 단축 신청 링크의 robots.txt는 HTTP 400을 반환했습니다. G.A.S. 신청 사이트의 robots.txt는 HTML 응답이었습니다. 해당 링크들은 확인 실패로 저장됩니다.
- 중동 공식 채널은 Sharjah 약관과 MBZUAI robots.txt 응답 등으로 지속 수집 소스 확보가 남았습니다. 국제 공연 공고 확대 후보는 IETM, CINARS, Esplanade의 후속 회차, Sado Island Galaxy Art Festival입니다. 남미·아프리카의 다음 후보는 Funarte, Casa Wabi의 후속 회차와 Pro Helvetia South America입니다.

## 스키마·자동 실행 검증과 비용

- Python 테스트 15개 통과. 날짜 정밀도, 일본어·유럽어 날짜 표현, 시간대 변환, 자격·금액 근거, OpenAI 응답 검사, 캐시, 소스 장애 격리, robots.txt, 429 재시도와 중복 제거를 확인했습니다.
- 격리 PostgreSQL에서 마이그레이션을 두 번 적용했습니다. 국내 기존 행, RLS, 초안과 만료·취소 공고 제외 조건, 수집 키 제약을 확인했습니다. Supabase 요청 구성은 모의 응답으로 검증했습니다. 운영 프로젝트의 실제 스키마 조회와 적재는 연결 정보가 없어 미검증입니다.
- GitHub 기본 브랜치에 등록된 워크플로와 최근 실행 기록이 각각 0건이었습니다. 새 워크플로는 `actionlint`를 통과했습니다. GitHub 호스팅 러너 실행은 기본 브랜치 등록 후 검증할 항목입니다.
- OpenAI 실호출 0건, 실제 비용 $0. GPT-6 Luna에서 새 공고 1건당 입력 4,000토큰과 출력 1,000토큰을 가정하면 100건에 약 **US$0.09**입니다. 월 30일 동안 매일 새 가공이 50건씩 발생하는 경우 약 **US$1.35**입니다. [OpenAI GPT-6 Luna 가격표](https://developers.openai.com/api/docs/models/gpt-6-luna)

## 변경 파일

- [README](../README.md), [환경 변수 예제](../.env.example), [의존성](../requirements.txt)
- [실행 진입점](../scripts/update_opportunities.py), [소스 레지스트리](../config/global_sources.json), [수집 워크플로](../.github/workflows/collect-opportunities.yml)
- [해외 공고 어댑터](../crawlers/global_sources.py), [공개 HTTP 클라이언트](../crawlers/public_http.py), [아트모아 파서](../crawlers/artmore.py)
- [설정](../core/config.py), [검증](../core/validate.py), [날짜·상태](../core/global_dates.py), [장르·유형](../core/global_taxonomy.py), [한국어 가공](../core/global_enrich.py), [해외 정규화](../core/global_opportunity.py)
- [수집 파이프라인](../core/global_pipeline.py), [중복 제거](../core/global_dedupe.py), [SQLite 상태·캐시](../core/global_store.py), [Supabase 동기화](../core/supabase_sync.py)
- [마이그레이션](../supabase/manual-migrations/202612070001_global_opportunity_details_proposal.sql), [자동 테스트](../tests/test_global_pipeline.py), [기술 문서](global-pipeline.md)
