#!/usr/bin/env python3
"""
Oracle DB 스키마 + API 문서를 결합한 LLM 전문가 AI 어시스턴트
"""
import ollama
import oracledb
import json
import pandas as pd
import glob
import os

# 데이터베이스 연결 정보
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "1521"))
DB_SERVICE_NAME = os.environ.get("DB_SERVICE_NAME", "ORCL")
DB_USERNAME = os.environ.get("DB_USERNAME")
DB_PASSWORD = os.environ.get("DB_PASSWORD")

# 코멘트 CSV 파일 경로 (예: ./data/Comments_*.csv)
COMMENTS_CSV_DIR = os.environ.get("COMMENTS_CSV_DIR", "./data")

class FinalExpertAssistant:
    def __init__(self):
        self.load_knowledge_base()
        self.create_expert_system_prompt()

    def load_knowledge_base(self):
        """모든 지식베이스 로드"""
        print("📚 완전 지식베이스 로딩...")

        # 데이터베이스 테이블 설명 로드
        self.table_descriptions = {}
        self.column_descriptions = {}

        csv_files = glob.glob(os.path.join(COMMENTS_CSV_DIR, "Comments_*.csv"))
        for csv_file in csv_files:
            if 'LEGEND' in csv_file:
                continue

            try:
                df = pd.read_csv(csv_file)
                if len(df.columns) >= 4:
                    df.columns = ['TABLE_NAME', 'TABLE_COMMENT', 'COLUMN_NAME', 'COLUMN_COMMENT'] + list(df.columns[4:])

                for _, row in df.iterrows():
                    if pd.notna(row.get('TABLE_NAME')):
                        table_name = row['TABLE_NAME']
                        if pd.notna(row.get('TABLE_COMMENT')) and table_name not in self.table_descriptions:
                            self.table_descriptions[table_name] = row['TABLE_COMMENT']

                        if pd.notna(row.get('COLUMN_NAME')) and pd.notna(row.get('COLUMN_COMMENT')):
                            key = f"{table_name}.{row['COLUMN_NAME']}"
                            self.column_descriptions[key] = row['COLUMN_COMMENT']
            except:
                continue

        print(f"✅ 로드 완료: 테이블 {len(self.table_descriptions)}개, 컬럼 {len(self.column_descriptions)}개")

    def create_expert_system_prompt(self):
        """전문가 시스템 프롬프트 생성"""
        self.system_prompt = f"""당신은 Oracle 데이터베이스 시스템의 최고 전문가입니다.

💾 데이터베이스 구조:
- 서버: {DB_HOST}:{DB_PORT}/{DB_SERVICE_NAME}
- 사용자: {DB_USERNAME}
- 테이블 설명: {len(self.table_descriptions)}개 보유
- 컬럼 설명: {len(self.column_descriptions)}개 보유

🎯 전문 영역:
1. Oracle 데이터베이스 스키마 설계 및 최적화
2. RESTful API 아키텍처 및 설계
3. 비즈니스 로직 및 워크플로우
4. 웹 어플리케이션 보안 및 성능
5. 데이터 분석 및 리포팅

답변 원칙:
- 정확한 테이블명/컬럼명 사용
- 실무에서 바로 사용 가능한 SQL 제공
- 보안 및 성능 고려사항 포함
- 구체적이고 실용적인 솔루션 제시"""

    def connect_to_db(self):
        """데이터베이스 연결"""
        try:
            dsn = f"{DB_HOST}:{DB_PORT}/{DB_SERVICE_NAME}"
            return oracledb.connect(user=DB_USERNAME, password=DB_PASSWORD, dsn=dsn)
        except Exception as e:
            return None

    def execute_safe_query(self, query, max_rows=20):
        """안전한 쿼리 실행 (SELECT 전용)"""
        if not query.strip().upper().startswith('SELECT'):
            return "⚠️ 보안상 SELECT 쿼리만 실행 가능합니다."

        connection = self.connect_to_db()
        if not connection:
            return "❌ 데이터베이스 연결 실패"

        try:
            cursor = connection.cursor()
            cursor.execute(query)

            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchmany(max_rows)

            if not rows:
                return "📭 조회 결과가 없습니다."

            result = f"📊 조회 결과 ({len(rows)}행)\n"
            result += "=" * 50 + "\n"

            for i, row in enumerate(rows, 1):
                row_data = []
                for value in row:
                    if value is None:
                        row_data.append("NULL")
                    elif isinstance(value, str) and len(value) > 20:
                        row_data.append(f"{value[:20]}...")
                    else:
                        row_data.append(str(value))
                result += f"{i:2d}. " + " | ".join(row_data) + "\n"

            return result

        except Exception as e:
            return f"❌ 쿼리 실행 오류: {e}"
        finally:
            connection.close()

    def get_table_details(self, table_name):
        """테이블 상세 정보"""
        table_name = table_name.upper()

        info = f"📋 {table_name} 테이블 상세 정보\n"
        info += "=" * 50 + "\n"

        # 테이블 설명
        if table_name in self.table_descriptions:
            info += f"📝 설명: {self.table_descriptions[table_name]}\n\n"

        # 컬럼 정보 쿼리
        query = f"""
        SELECT column_name, data_type, data_length, nullable, column_id, data_default
        FROM user_tab_columns
        WHERE table_name = '{table_name}'
        ORDER BY column_id
        """

        connection = self.connect_to_db()
        if connection:
            try:
                cursor = connection.cursor()
                cursor.execute(query)
                columns = cursor.fetchall()

                if columns:
                    info += "🔹 컬럼 정보:\n"
                    for col in columns:
                        col_name, data_type, data_length, nullable, col_id, default_val = col
                        null_info = "NULL 허용" if nullable == 'Y' else "NOT NULL"

                        info += f"  {col_id:2d}. {col_name}: {data_type}"
                        if data_length:
                            info += f"({data_length})"
                        info += f" {null_info}"

                        # 컬럼 설명 추가
                        col_key = f"{table_name}.{col_name}"
                        if col_key in self.column_descriptions:
                            info += f" - {self.column_descriptions[col_key]}"

                        if default_val:
                            info += f" [기본값: {default_val}]"

                        info += "\n"

                # 행 수 확인
                cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
                row_count = cursor.fetchone()[0]
                info += f"\n📊 총 행 수: {row_count:,}개\n"

            except Exception as e:
                info += f"❌ 테이블 정보 조회 실패: {e}\n"
            finally:
                connection.close()

        return info

    def expert_chat(self, user_message):
        """전문가 수준 채팅"""
        # 명령어 처리
        if user_message.upper().startswith('/TABLE '):
            table_name = user_message[7:].strip()
            return self.get_table_details(table_name)

        if user_message.upper().startswith('/SQL '):
            query = user_message[5:].strip()
            return self.execute_safe_query(query)

        # 일반 대화
        try:
            response = ollama.chat(
                model='gpt-oss:20b',
                messages=[
                    {'role': 'system', 'content': self.system_prompt},
                    {'role': 'user', 'content': user_message}
                ]
            )
            return response['message']['content']
        except Exception as e:
            return f"❌ 응답 생성 중 오류: {e}"

    def run_demo(self):
        """데모 실행"""
        print("🎯 Oracle DB + LLM 전문가 AI - 데모")
        print("=" * 60)
        print("명령어: /TABLE <테이블명>, /SQL <쿼리>, 또는 자연어 질문")
        print("=" * 60)

        demo_questions = [
            "데이터베이스 전체 구조를 설명해주세요",
            "/table USER_TABLES",
            "API 워크플로우를 설명해주세요",
            "/sql SELECT TABLE_NAME FROM USER_TABLES WHERE ROWNUM <= 5",
        ]

        for i, question in enumerate(demo_questions, 1):
            print(f"\n{'='*60}")
            print(f"🔸 데모 {i}: {question}")
            print(f"{'='*60}")

            response = self.expert_chat(question)
            print(f"🤖 전문가 답변:\n{response}")

            input("\n⏸️  계속하려면 Enter를 누르세요...")

def main():
    print("🚀 Oracle DB + LLM 전문가 AI 시작")

    expert = FinalExpertAssistant()
    expert.run_demo()

if __name__ == "__main__":
    main()
