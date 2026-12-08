# 해외 공고 확장과 운영 적용 준비

2026-12-08 10:51 KST 공식 원문 확인 기준입니다. 국내 보관 44건 중 이번 실행에서 모집 중 38건을 확인했습니다. 해외 인벤토리는 210건이며 공식 원문 기준으로 중복 제거한 공고는 모집 종료분을 포함해 131건입니다.

| 개발 KPI | 이전 | 이번 | 목표 |
| --- | ---: | ---: | ---: |
| 공식 모집 중 고유 해외 공고 | 60 | 82 | 100 |
| 한국 예술가 지원 가능 | 19 | 31 | 50 |
| 작품 단위 지원 | 31 | 46 | 60 |
| 경제적 지원 확인 | 18 | 24 | 40 |
| 정상 수집처 | 58 | 87 | 80 |
| 한국어 제목·요약 | 55 | 82 | 82 |

목표까지 공식 모집 중 18건, 한국 예술가 지원 가능 19건, 작품 지원 14건, 경제적 지원 16건이 남았습니다. 접근 제한, 같은 공고의 교차 게시, 접수 전후 구간, 국적·거주 요건, 지원 항목 미명시를 구분했습니다. 수집처가 정상 파싱되더라도 해당 회차가 모집 중인지는 따로 확인했습니다.

## 기존 자격과 신청 경로 재검증

이전 자격 미확인 32건 중 가능 1건, 조건부 5건, 제한 3건으로 변경했습니다. 23건은 공식 자료에서 확정할 근거가 부족해 미확인 상태를 유지했습니다. 최종 모집 중 전체는 가능 31건, 조건부 13건, 제한 9건, 미확인 29건입니다. 현재 공고·요강·FAQ에서 일치하는 조건과 근거 URL을 구조화했습니다.

신청 경로는 reachable 25건, portal_reachable 4건, login_required 3건, robots_policy 21건, access_restricted 0건, not_found 22건입니다. 포털 확인과 실제 신청 페이지 확인을 구분했고 로그인·robots 정책을 우회하지 않았습니다. 모집 중 공고의 품질 등급은 A 15건, B 58건, C 0건, D 9건입니다. D에는 한국 지원 제한이 확인된 모집 중 공고가 포함됩니다. [등급 기준과 운영 절차](global-pipeline.md#데이터-품질과-운영-검수)

## 신규 대표 작품 공고 14건

공식 원문과 모집 기간을 확인하고 한국 예술가 지원 근거와 작품 단위 제출 근거가 있는 신규 공고입니다. 조건부에는 현지 기반·협업·창작 경력 등 추가 조건이 있습니다.

| 신규 공고 | 국가 | 원문 마감일 | 한국 지원 | 근거 |
| --- | --- | --- | --- | --- |
| 유럽 미디어아트 페스티벌 2027 작품 공모 | DE | 2026-12-15 | 가능 | [공식 원문](https://ff.emaf.de/files/docs/emaf-40_call-for-entries_reglement.pdf) |
| 레드 아트 프라이즈 2027 전시 공모 | AU | 2026-12-20 | 가능 | [공식 원문](https://www.redgallery.com.au/red-art-prize-2027) |
| 베네치아 MINORIA 사진·디지털 아트 전시 공모 | IT | 2026-12-20 | 가능 | [공식 원문](https://www.castelloart.com/post/minoria-latent-photography-and-digital-art-open-call) |
| 아테네 뮤직 위크 2027 쇼케이스 공모 | GR | 2026-12-20 | 가능 | [공식 원문](https://athensmusicweek.gr/news/athens-music-week-2027-open-call-for-showcase-artists) |
| 핫독스 2027 국제 다큐멘터리 영화 공모 | CA | 2027-01-04 | 가능 | [공식 원문](https://hotdocs.ca/industry/submit/submit-a-film) |
| 크란 사진 페스티벌 2027 전시 공모 | SI | 2027-01-10 | 가능 | [공식 원문](https://kranjfotofest.org/en/open-call-2027/) |
| 픽토플라스마 2027 캐릭터 애니메이션 공모 | DE | 2027-01-11 | 가능 | [공식 원문](https://conference.pictoplasma.com/animation/) |
| 슈투트가르트 국제 애니메이션 영화제 2027 출품 공모 | DE | 2027-01-15 | 가능 | [공식 원문](https://itfs.de/en/professionals_talents/submit/) |
| 오버하우젠 국제 단편영화제 2027 출품 공모 | DE | 2027-01-18 | 가능 | [공식 원문](https://www.kurzfilmtage.de/en/press/detail/call-for-entries-2027/) |
| 인스브루크 국제영화제 2027 장편 공모 | AT | 2027-01-31 | 가능 | [공식 원문](https://iffi.at/en/news/film-submissions-iffi-36-may-25-to-30-2027/) |
| 할리우드 노스 국제영화제 2027 단편 공모 | CA | 2027-01-31 | 가능 | [공식 원문](https://hollywoodnorthfilmfestival.org/submit) |
| 곤 밀리 국제 영상예술 레지던시 2027 | AL | 2027-02-10 | 가능 | [공식 원문](https://gjonmili-ivaf.com/residency/) |
| 퍼시픽 댄스 페스티벌 2027 작품 공모 | NZ | 2026-12-15 | 조건부 | [공식 원문](https://www.pacificdance.org.nz/pacific-dance-festival-2027-artist-callout) |
| 아키요시다이 국제 예술가 레지던시 2027 | JP | 2027-01-17 | 조건부 | [공식 원문](https://aiav.jp/en/11378/) |

공식 출처는 아시아·오세아니아·중남미 후보를 우선 검토했습니다. 아키요시다이, 뉴 웍스, 인스브루크, 아테네 뮤직 위크 등에서 다음 회차 확인용 공식 목록·상시 접수 안내를 기록했습니다. 신규 정상 수집처 예시는 다음 문서에 등록되어 있습니다. [ITFS Stuttgart](https://itfs.de/en/professionals_talents/submit/) · [Pictoplasma](https://conference.pictoplasma.com/animation/) · [Sehsüchte](https://sehsuechte.de/en/call-for-entries/) · [Gjon Mili International Video Art Festival](https://gjonmili-ivaf.com/wp-content/uploads/2026/10/Gjon_Mili_Residency_2027_Programme_Details.pdf) · [Delfina Foundation and Espacio 23](https://www.delfinafoundation.com/wp-content/uploads/media/Guidance-Notes_Delfina-Foundation-x-Espacio-23_2027_2028-1.pdf) · [Hollywood North International Film Festival](https://hollywoodnorthfilmfestival.org/submit) · [Athens Music Week](https://athensmusicweek.gr/opportunities) · [International Film Festival Innsbruck](https://iffi.at/en/submissions/) · [Kranj Foto Fest](https://kranjfotofest.org/en/open-call-2027/) · [Castello Art](https://www.castelloart.com/post/minoria-latent-photography-and-digital-art-open-call) · [Fondazione Giorgio Cini](https://www.cini.it/wp-content/uploads/2026/11/PR-DAIR-2027-ENG.pdf) · [Emerging Artists Association](https://www.tujazz.com/qna)

## 자동화와 운영 적용

일일 실행 252초, AI API 비용 0달러입니다. 일일 수집·실패 재시도·공식 감사·변경 보고서가 생성됐고, 해당 실행에서 Funarte 목록 한 곳은 부분 실패가 재현됐습니다. 최종 레지스트리에서는 하위 목록이 개별 공고처럼 들어오는 어댑터를 비활성화했습니다. 멜버른 국제영화제와 자이푸르 국제영화제는 공식 안내를 확인했으나 HTML 어댑터가 본문을 분리하지 못해 정기 수집에서 제외했습니다. 이후 추가 실수집과 최종 감사를 완료했습니다. 최종 감사 비교에서 새 공식 모집 중 23건, 새 한국 지원 가능 12건을 확인했습니다.

운영 Supabase와 동일한 기존 기회 계약의 격리 PostgreSQL에서 해외 검수 초안 82건, 동일 배치 재실행, 배치 UUID 재사용 검증, 충돌 롤백 및 기존 국내 행 보존을 검증했습니다. 프로덕션 DB 쓰기·스케줄 변경·자동 공개는 0건입니다. [적용 전 사용자 설정과 복구](global-staging.md#운영-설정과-검증)

다음 개발에서는 공식 모집 중 부족분을 아시아·오세아니아·중남미의 공연 및 공동제작 목록에서 우선 보강하고, 미확인 신청 경로와 자격부터 재검증합니다.
