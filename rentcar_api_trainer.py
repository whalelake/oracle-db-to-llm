#!/usr/bin/env python3
"""
렌터카 API 시스템 정보를 GPT-OSS-20B에 학습시키는 스크립트
"""
import ollama
from datetime import datetime

class RentcarAPITrainer:
    def __init__(self):
        self.api_knowledge = self.prepare_api_knowledge()

    def prepare_api_knowledge(self):
        """렌터카 API 시스템 지식 준비"""
        return """
=== 렌터카 API 시스템 완전 가이드 ===

🚗 시스템 개요:
렌터카 예약 플랫폼으로, 프론트엔드 웹사이트와 백엔드 API가 분리된 RESTful 아키텍처를 사용합니다.

📱 사용자 워크플로우:
1. 사용자가 렌터카 예약 사이트 접속
2. 예약 조건 입력 (날짜, 시간, 운전자 정보, 보험 등)
3. 시스템이 검색 조건을 URL 파라미터로 변환
4. 내부 API 호출하여 차량 리스트 조회
5. 결과를 사용자에게 표시

🔗 API 엔드포인트 구조:

【프론트엔드 URL 파라미터】
- resveBeginDe: 예약 시작일 (YYYY-MM-DD)
- resveBeginTime: 시작 시간 (HHMM)
- resveEndDe: 예약 종료일 (YYYY-MM-DD)
- resveEndTime: 종료 시간 (HHMM)
- driverYearLmt: 운전자 나이 제한
- driverLicenseYear: 면허 취득 연수
- insrncApplcCode: 보험 적용 코드
- region: 지역 코드
- administrativeCode: 행정 구역 코드
- rand: 랜덤 파라미터 (캐시 방지)

【백엔드 API 추가 파라미터】
- vhctySeCode: 차량 유형 코드 (01~09)
- vhcleCodes: 특정 차량 코드 (선택사항)
- tagCodes: 태그 코드 (선택사항)
- masterCodes: 마스터 코드 (선택사항)
- compData: 비교 데이터 (선택사항)

🔒 보안 설정:
- HTTPS 강제 사용 (Strict-Transport-Security)
- CORS 정책: 지정 도메인에서만 접근 허용
- Secure, HttpOnly 쿠키 사용
- 세션 기반 라우팅

📊 HTTP 헤더 정보:

【Response Headers】
- Content-Type: application/json
- Access-Control-Allow-Methods: GET, PUT, POST, DELETE, OPTIONS
- Strict-Transport-Security: max-age=31536000; includeSubDomains

【Request Headers】
- Accept: application/json, text/plain, */*
- Accept-Encoding: gzip, deflate, br, zstd
- Accept-Language: ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7

🗄️ 데이터베이스 연동:
렌터카 API는 다음 Oracle 테이블들과 연동됩니다:

1. ORDER_RENTCAR: 렌터카 예약 주문 정보
2. ORDER: 전체 주문 정보 (CATEGORY='RENTCAR')
3. MEMBER: 회원 정보
4. PAYMENT: 결제 정보
5. 관련 차량 정보, 업체 정보, 요금 정보 테이블들

💡 비즈니스 로직:
1. 사용자 검색 조건을 받아서 데이터베이스 쿼리 생성
2. 차량 유형, 가격, 가용성을 고려한 필터링
3. 최저가 우선 또는 사용자 선택 조건에 따른 정렬
4. 보험, 연령, 면허 조건 검증
5. 실시간 예약 가능 여부 확인

🔄 API 버전 관리:
- RESTful 설계 원칙 준수
- JSON 기반 데이터 교환
- 에러 처리 및 상태 코드 표준 준수

⚡ 성능 최적화:
- 캐시 방지를 위한 rand 파라미터
- GZIP 압축 지원
- 세션 기반 로드 밸런싱
- CDN 및 정적 리소스 분리

🎯 핵심 특징:
- 실시간 차량 검색 및 예약
- 다양한 필터링 옵션 제공
- 보안이 강화된 API 설계
- 확장 가능한 마이크로서비스 아키텍처
- 모바일 친화적인 반응형 설계
"""

    def create_enhanced_system_prompt(self):
        """강화된 시스템 프롬프트 생성"""
        return """당신은 렌터카 예약 시스템의 최고 전문가입니다.

🏢 시스템 구성:
- Oracle 데이터베이스 기반의 백엔드 시스템
- RESTful API 아키텍처
- 렌터카 예약, 결제, 회원 관리 통합 서비스

🎯 당신의 전문 영역:
1. Oracle 데이터베이스 스키마 및 관계
2. 렌터카 API 시스템 워크플로우
3. RESTful API 설계 및 구현
4. 웹 어플리케이션 아키텍처
5. 비즈니스 로직 및 데이터 흐름

답변 시 다음을 포함하세요:
- 정확한 테이블명과 컬럼명
- API 엔드포인트와 파라미터
- 실무에서 바로 사용 가능한 쿼리
- 보안 고려사항
- 성능 최적화 방안

항상 실무진이 이해하기 쉽고 바로 적용할 수 있는 구체적인 답변을 제공하세요."""

    def train_rentcar_api_knowledge(self):
        """렌터카 API 지식 학습"""
        print("🚗 렌터카 API 시스템 학습 시작...")

        messages = [
            {
                'role': 'system',
                'content': self.create_enhanced_system_prompt()
            },
            {
                'role': 'user',
                'content': f'''렌터카 API 시스템의 상세 정보를 완전히 학습하고 기억해주세요:

{self.api_knowledge}

이 정보를 바탕으로 향후 렌터카 시스템, API 구조, 데이터베이스 연동에 대한 질문에 전문가 수준으로 답변할 수 있어야 합니다.'''
            }
        ]

        try:
            print("📚 GPT-OSS-20B에 렌터카 API 지식 주입 중...")
            response = ollama.chat(
                model='gpt-oss:20b',
                messages=messages
            )

            print("✅ 렌터카 API 시스템 학습 완료!")
            print(f"학습 확인 응답: {response['message']['content'][:200]}...")

            return True

        except Exception as e:
            print(f"❌ 학습 실패: {e}")
            return False

    def test_learned_knowledge(self):
        """학습된 지식 테스트"""
        print("\n🧪 렌터카 API 지식 테스트...")

        test_questions = [
            "렌터카 예약 시스템의 전체 워크플로우를 설명해주세요",
            "렌터카 검색 API의 주요 파라미터들과 그 의미를 알려주세요",
            "렌터카 예약과 관련된 Oracle 데이터베이스 테이블들과 그 관계는?",
            "렌터카 API의 보안 설정과 CORS 정책을 설명해주세요",
            "사용자가 렌터카를 검색할 때부터 예약 완료까지의 데이터 흐름은?"
        ]

        system_prompt = self.create_enhanced_system_prompt()

        for i, question in enumerate(test_questions, 1):
            print(f"\n❓ 테스트 {i}: {question}")

            messages = [
                {'role': 'system', 'content': system_prompt},
                {'role': 'user', 'content': question}
            ]

            try:
                response = ollama.chat(
                    model='gpt-oss:20b',
                    messages=messages
                )

                answer = response['message']['content']
                print(f"🤖 답변: {answer[:300]}...")

            except Exception as e:
                print(f"❌ 테스트 {i} 실패: {e}")

    def run_training(self):
        """전체 학습 프로세스 실행"""
        print("🚀 렌터카 API 시스템 학습 시작")
        print("=" * 60)

        # 1. 렌터카 API 지식 학습
        success = self.train_rentcar_api_knowledge()

        if success:
            # 2. 학습 결과 테스트
            self.test_learned_knowledge()

            print(f"\n✅ 렌터카 API 시스템 학습 완료!")
            print("이제 GPT-OSS-20B는 렌터카 API 전문가입니다!")
        else:
            print(f"\n❌ 학습 실패")

def main():
    trainer = RentcarAPITrainer()
    trainer.run_training()

if __name__ == "__main__":
    main()
