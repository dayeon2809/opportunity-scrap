# AWS 서울 리전 월 비용 가정

공식 AWS Price List의 2026-12-08 KST 서울 리전 온디맨드 단가를 사용했습니다. 730시간, USD, 세전 가정입니다. RDS 스토리지 gp3 기본 단가는 Single-AZ GB-월 0.131달러, Multi-AZ GB-월 0.262달러입니다. [AWS 가격 목록 사용법](https://docs.aws.amazon.com/awsaccountbilling/latest/aboutv2/using-the-aws-price-list-bulk-api-fetching-price-list-files-manually.html) · [서울 RDS 단가](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonRDS/current/ap-northeast-2/index.json)

| 시나리오 | 계산 | 월 기본비 |
| --- | --- | ---: |
| 개발 검증 가정 | db.t4g.micro Single-AZ 0.025/h × 730 + 20 GB × 0.131 | $20.87 |
| 소규모 스테이징 가정 | db.t4g.small Single-AZ 0.051/h × 730 + 40 GB × 0.131 | $42.47 |
| 운영 후보 | db.t4g.small Multi-AZ 0.102/h × 730 + 40 GB × 0.262 | $84.94 |
| Fargate API 비교 | ARM 0.25 vCPU × 0.03725/h + 메모리 0.5 GB × 0.00409/h, 730시간 | $8.29/태스크 |

운영 후보에 상시 Fargate 2태스크를 추가한 컴퓨팅·스토리지 하한은 월 약 $101.52입니다. 실제 비용에는 API Gateway 또는 ALB, 로그·백업 추가분, 데이터 전송, Secrets Manager, 필요 시 NAT/PrivateLink와 RDS Proxy, T4g 크레딧, 세금이 추가됩니다. Lambda 기반안은 월 호출 수·실행시간·메모리·전송량을 측정해 비교합니다. 전환 전에 AWS Pricing Calculator에서 계정과 예상 트래픽을 입력해 검토합니다. [AWS Pricing Calculator](https://calculator.aws/) · [서울 Fargate 단가](https://pricing.us-east-1.amazonaws.com/offers/v1.0/aws/AmazonECS/current/ap-northeast-2/index.json)
