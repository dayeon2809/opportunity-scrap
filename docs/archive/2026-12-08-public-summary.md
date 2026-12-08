# 해외 예술 공고 데이터 검증

2026-12-08 KST · 구현 커밋 `183ec3c`

기존 해외 공고 79건을 전수 재검사하고, 공연·공동제작·XR 공고를 중심으로 공식 출처 10곳에서 새로 수집했습니다. 중복을 정리한 최종 인벤토리는 88건입니다. 공식 원문이 확인된 고유 공고 65건 중 37건이 모집 중이었고, 그중 12건은 한국 예술가의 지원 가능 근거를 확인했습니다. 별도 요건 충족 시 지원 가능한 공고는 2건이었습니다.

PRISMA는 20–60분의 공연 작품을 모집하고 숙박과 공연료를 제공합니다. Binário는 예술기술 공동제작에 €10,000을 지원합니다. Future Vision Lab은 신규·기존 돔 작품을 별도 부문으로 모집하며 국적 제한을 두지 않습니다. [PRISMA 공모](https://freight.cargo.site/m/R3162891580689822697206769725524/PRISMA_2027_International_Open_Call.pdf) · [Binário 공모](https://www.gnration.pt/en/event/2026/binario-opencall/?noredirect=en_US) · [Future Vision Lab 공모](https://open-call.clab.org.tw/template/fvl-2027/assets/docs/guideline-en.pdf)

검증한 작품 조건과 지원 근거는 로컬 JSON으로 내보낼 수 있습니다. 격리 PostgreSQL에 검증 데이터 65건을 적재해 중복 방지와 재시도를 시험했고, 국내 SQLite 공고 20건은 기준본과 일치했습니다. Python 테스트 22개를 통과했습니다. [실행 집계 JSON](2026-12-08-execution.json) · [실행 스크린샷](2026-12-08-execution.png) · [개발 기록](../../DEVELOPMENT_LOG.md)
