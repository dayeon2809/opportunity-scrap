# 해외 공고 확장 실수집 결과

2026-12-08 10:20 KST 등록 공고 확인 기준입니다. SQLite 사본으로 국내·해외 일일 수집을 실행하고, 해외 인벤토리의 공식 원문과 신청 경로를 다시 확인했습니다.

## 목표 대비 결과

| 지표 | 작업 기준 | 이번 실측 |
| --- | ---: | ---: |
| 해외 고유 인벤토리 | 79 | 154 |
| 공식 원문 확인 후 중복을 제거한 해외 공고 | — | 93 |
| 공식 원문에서 모집 중인 고유 해외 공고 | 24 | **60 / 목표 100** |
| 공식 출처 후보 검토 | — | **90 / 목표 50** |
| 정상 수집한 해외 출처 | — | **58 / 목표 20** |
| 국내 인벤토리 | 20 | 33 |
| 이번 수집에서 유효한 국내 모집 중 공고 | — | 28 |

레지스트리에는 123곳을 등록했고 97곳에 공개 URL 접근, 파싱 또는 제외 검토 기록을 남겼습니다. 공식 출처 후보 90곳은 디렉터리 중개 소스와 범위 외 후보를 제외한 수입니다. 수집한 해외 출처 58곳 중 55곳은 주최기관·공식 발행처입니다. HIAP 1곳에서는 현재 공고가 없음을 확인했습니다.

최종 지역 분포는 유럽 23건 · 미확인 5건 · 오세아니아 12건 · 북미 7건 · 아시아 7건 · 중동 1건 · 아프리카 2건 · 중남미 3건입니다. 국내 SQLite 보관 행에는 과거 회차와 기간 종료 건이 포함되어 있습니다.

## 해외 모집 중 공고의 품질

| 지표 | 건수 |
| --- | ---: |
| 한국 예술가 지원 가능 / 조건부 | 19 / 6 |
| 한국 예술가 지원 제한 / 미확인 | 3 / 32 |
| 작품 단위 제출 | 31 |
| 확인 가능한 경제적 지원 | 18 |
| 항공료 / 일반 여행비 / 숙박 | 1 / 4 / 12 |
| 공연료 / 제작비 지원 | 2 / 1 |
| 공개 신청 페이지 / 접수 포털 접근 확인 | 16 / 3 |
| 신청처 제한 / 링크 미확인 | 23 / 14 |

집계는 주최 측의 공식 원문과 현재 접수 기간에 근거합니다. 종료·취소·시작 전·모집 상태 미확인 건과 중복 회차를 모집 수에서 제외했습니다. 신청처 공개 GET 결과는 별도로 기록했습니다. 작품 건수는 작품 단위 제출이 명시된 공고를 뜻합니다. 경제적 지원은 공연료, 지원금, 제작비, 항공·교통·숙박 중 하나 이상이 확인된 공고를 한 번씩 셌습니다. 신청비와 경연 상금은 경제적 지원 건수에서 제외했습니다.

공식 모집 중 고유 공고 60건 중 55건에 한국어 제목과 요약을 확인했습니다. 확인할 수 없는 한국어 설명과 위치는 `unknown`을 표시합니다. 금액, 시각, 지원 여부 등 자료형이 있는 값의 `null`은 미확인 상태를 뜻합니다.

## 신규 공식 수집처 20곳

| 권역 | 신규 | 공식 출처 |
| --- | ---: | --- |
| 유럽 | 12곳 | [Baltic Nordic Fringe Network](https://www.balticnordicfringenetwork.com/artist-call.html) · [Dublin Fringe Festival](https://www.fringefest.com/news/dublin-fringe-festival-2027-how-to-apply) · [Tanzpol Berlin](https://tanzpol-berlin.de/open-call-2027/) · [Rampenlichter Festival](https://rampenlichter.com/english/) · [Boom Festival](https://www.boomfestival.org/news/applications-to-join-boom-festival-2027) · [MINT Chinese Film Festival](https://www.unicornscreening.com/submissions-2027) · [Annecy Festival / Mifa](https://www.annecyfestival.com/sites/default/files/2026-11/Mifa_Pitches_2027_Submissions_and_Regulations.pdf) · [Play with Food](https://www.playwithfood.it/open-call-per-ledizione-2027-del-festival-scadenza-10-gennaio-2027/) · [Hidden Door](https://hiddendoorarts.org/theatre-open-call-for-hidden-door-2027/) · [Turn Dance Platform](https://turnmcr.posthaven.com/) · [Dance Festival Malta](https://www.festivals.mt/post/dfm2027-future-manifest-a-collective-dance-theatre-creation) · [Berliner Bürgerstiftung](https://www.bbk-berlin.de/sites/default/files/tender/upload/2026-11/BB-Stiftung_OpenCall_VeryImportantPublic_2027_DE-EN.pdf) |
| 아시아 | 3곳 | [CCCL Film Festival](https://www.ccclfilmfestival.com/en/submit) · [Hong Kong AI International Film Festival](https://www.hkaiiff.org/en/festival/2027/documents/entry-guide) · [Japan International Film Festival](https://www.jpiff.com/) |
| 북미 | 2곳 | [SummerWorks Performance Festival](https://summerworks.ca/2027-summerworks-call-for-sub/) · [BorderLight Fringe Festival](https://www.borderlightcle.org/2027artist/) |
| 오세아니아 | 2곳 | [Tropfest](https://www.tropfest.com/enter) · [Doc Edge](https://docedge.nz/whats-on/industry/pitch/) |
| 중동 | 1곳 | [Fujairah International Monodrama Festival](https://fimf.ae.org/participation-en-2027-uuid787896765454577/) |

## 대표 해외 공고 10건

시각이 확인된 경우에만 원문 기준 시각과 시간대를 표시했습니다.

| 공고 | 국가 | 마감 | 한국 지원 | 공식 링크 |
| --- | --- | --- | --- | --- |
| 서머웍스 공연 페스티벌 2027·2028 공모 | CA | 2026-12-20 23:59 EST | 가능 | [공식 원문](https://summerworks.ca/2027-summerworks-call-for-sub/) |
| 발트·노르딕 프린지 네트워크 2027 아티스트 공모 | 복수 국가 | 2026-12-21 | 가능 | [공식 원문](https://www.balticnordicfringenetwork.com/artist-call.html) |
| 더블린 프린지 페스티벌 2027 공연 공모 | IE | 2027-01-18 14:00 GMT | 미확인 | [공식 원문](https://www.fringefest.com/news/dublin-fringe-festival-2027-how-to-apply) |
| 푸자이라 국제 모노드라마 페스티벌 2027 공모 | AE | 2026-12-31 | 미확인 | [공식 원문](https://fimf.ae.org/participation-en-2027-uuid787896765454577/) |
| 닥 에지 피치 2027 다큐멘터리 프로젝트 공모 | NZ | 2026-12-20 | 가능 | [공식 원문](https://docedge.nz/whats-on/industry/pitch/) |
| CCCL 영화제 2027 기후·환경 영화 공모 | TH | 2027-01-31 23:59 PST | 가능 | [공식 원문](https://www.ccclfilmfestival.com/en/submit) |
| 트롭페스트 2027 단편영화 출품 | AU | 2027-01-05 22:00 AEDT | 조건부 | [공식 원문](https://www.tropfest.com/enter) |
| 프리스마 2027 국제 현대무용제 공모 | PA | 2026-12-31 | 가능 | [공식 원문](https://freight.cargo.site/m/R3162891580689822697206769725524/PRISMA_2027_International_Open_Call.pdf) |
| 퓨처 비전 랩 2027 돔 작품 공모 | TW | 2027-01-04 17:00 UTC+8 | 가능 | [공식 원문](https://open-call.clab.org.tw/template/fvl-2027/assets/docs/guideline-en.pdf) |
| 쿠오피오 무용제 2027 갈라 작품 공모 | FI | 2027-01-15 | 가능 | [공식 원문](https://kuopiodancefestival.fi/en/open-call-international-performance-proposals-for-gala-2027-2/) |

## 테스트와 운영 적용

- Python 자동 테스트 27개와 GitHub Actions 정적 검사 통과. 동일 SQLite를 사용하는 일일 작업의 중복 실행은 별도 테스트에서 종료 코드 75로 거부됐습니다.
- 국내·해외 실수집과 일일 보고가 종료 코드 0으로 완료됐습니다. 실패 소스가 없어 실수집 재시도가 발생하지 않았고, 실패 후 재시도와 감사 실행 순서는 자동 테스트에서 검증했습니다.
- 최종 오프라인 Supabase 계획은 60건 삽입입니다. 격리 PostgreSQL에서 마이그레이션을 두 번 적용했고 배치 60건 삽입, 동일 배치 신규 0건, 중복 충돌 시 전량 롤백, 검수 상태 보존, 기존 국내 행 보존을 확인했습니다.
- GitHub PR에는 테스트 워크플로만 연결했습니다. 운영 Supabase 쓰기와 운영 스케줄 변경은 0건입니다. 실제 적재 전에는 운영 계약과 접속 키를 확인하고 사용자 승인을 받습니다.
- 다음 수집에서 모집 중 목표까지 40건이 남았습니다. 공식 목록을 제공하는 아시아·오세아니아 및 중남미 기관을 우선 연결하고, 접수 제한 공고와 한국 자격 미확인 공고를 재검증합니다. [일일 운영](global-pipeline.md#일일-운영) · [스테이징 계약과 복구 계획](global-staging.md)
