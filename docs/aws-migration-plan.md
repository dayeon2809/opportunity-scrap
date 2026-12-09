# AWS 서울 리전 이전 설계

`ap-northeast-2`에서 API 계층과 DB를 분리합니다. 웹·앱과 Vercel 서버는 TLS로 API Gateway 또는 ALB를 호출합니다. Mac mini는 승인된 업로드 API를 호출하거나, 향후 사내 VPN을 통해 전용 쓰기 엔드포인트에 접속합니다. RDS에는 VPC의 앱 보안 그룹만 접근할 수 있게 구성합니다.

| 구성 | 선택과 운영 조건 |
| --- | --- |
| 데이터베이스 | 비공개 서브넷의 RDS for PostgreSQL 17. 개발 검증은 소형, 운영은 부하 테스트를 보고 Multi-AZ와 인스턴스 크기 결정 |
| 네트워크·TLS | 2개 AZ 사설 서브넷, 보안 그룹 최소 허용, DB public access 비활성, `sslmode=verify-full`과 RDS CA, API TLS |
| 실행 계층 | 초기에 API Gateway + Lambda 또는 단일 ECS Fargate 서비스 비교. 연결 동시성을 제한하고 풀을 재사용. 연결이 급증하는 경우 RDS Proxy 평가 |
| 수집 | Mac mini의 단일 스케줄러 유지 또는 ECS 예약 작업으로 이관. 전환 시 작업 소유자와 쓰기 권한을 한 곳으로 제한 |
| 비밀·로그 | Secrets Manager 보관 및 순환. 수집 실패·DB CPU·연결 수·지연·저장공간을 CloudWatch에 집계 |
| S3·백업 | 비공개 S3, 암호화, 객체 버전·보존 제한. RDS PITR 14일 초기값, 별도 스냅샷과 정기 복구 시험. AWS Backup은 중앙 정책 도입 시 검토 |
| 사용자 인증 | 이번 공고 전환에서는 Supabase Auth 사용자 UUID와 기존 서비스 인증을 유지. Cognito는 별도 전환으로 검토 |
| EC2 | 장기 크롤러 운영 형태에 필요할 경우 ECS 인프라와 별도로 비용·패치 책임 검토 |

AWS 문서의 VPC 내부 Lambda→RDS 경로와 RDS Proxy 네트워크 요구 사항을 설계 기준으로 사용합니다. 서울 리전에서 RDS·ECS ARM 단가는 공식 가격 목록에서 확인했습니다. 세부 기능과 서비스 버전은 IaC 생성 시 대상 계정 서비스 쿼터 및 서울 리전에서 다시 검증합니다. [Lambda/RDS 연결](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/lambda-rds-connect.html) · [RDS Proxy VPC 조건](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/rds-proxy-network-prereqs.html) · [RDS TLS](https://docs.aws.amazon.com/prescriptive-guidance/latest/patterns/enable-encrypted-connections-for-postgresql-db-instances-in-amazon-rds.html)

## 향후 IaC 저장소

`popok-infrastructure`를 별도 비공개 저장소로 관리하는 안을 준비했습니다. 구조는 `terraform/`, `environments/{dev,staging,production}/`, `database/`, `networking/`, `backup/`, `monitoring/`, `migration/`, `docs/`입니다. Terraform 상태는 계정·환경별 암호화 원격 상태로 분리하고 역할 기반으로 변경을 승인합니다. 현재 유료 자원과 저장소 생성은 적용 범위에 포함되지 않았습니다.
