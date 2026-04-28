#!/usr/bin/env python3
"""
Oracle 데이터베이스 정보를 GPT-OSS-20B에 학습시키는 스크립트
"""
import oracledb
import pandas as pd
import json
import ollama
from collections import defaultdict
import os
from datetime import datetime

# 데이터베이스 연결 정보
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "1521"))
DB_SERVICE_NAME = os.environ.get("DB_SERVICE_NAME", "ORCL")
DB_USERNAME = os.environ.get("DB_USERNAME")
DB_PASSWORD = os.environ.get("DB_PASSWORD")

class OracleToGPTTrainer:
    def __init__(self):
        self.connection = None
        self.db_schema = {}
        self.training_data = []

    def connect_to_oracle(self):
        """오라클 데이터베이스 연결"""
        try:
            dsn = f"{DB_HOST}:{DB_PORT}/{DB_SERVICE_NAME}"
            self.connection = oracledb.connect(user=DB_USERNAME, password=DB_PASSWORD, dsn=dsn)
            print(f"✓ Oracle DB 연결 성공: {DB_USERNAME}@{DB_SERVICE_NAME}")
            return True
        except Exception as e:
            print(f"✗ 데이터베이스 연결 실패: {e}")
            return False

    def extract_all_schemas(self):
        """모든 스키마 정보 추출"""
        cursor = self.connection.cursor()

        print("📊 전체 스키마 정보 수집 중...")

        # 1. 모든 테이블 정보
        tables_query = """
        SELECT table_name, num_rows, last_analyzed, tablespace_name
        FROM user_tables
        ORDER BY table_name
        """
        cursor.execute(tables_query)
        tables = cursor.fetchall()

        # 2. 모든 컬럼 정보
        columns_query = """
        SELECT table_name, column_name, data_type, data_length,
               nullable, column_id, default_length, data_default
        FROM user_tab_columns
        ORDER BY table_name, column_id
        """
        cursor.execute(columns_query)
        columns = cursor.fetchall()

        # 3. Primary Keys
        pk_query = """
        SELECT uc.table_name, uc.constraint_name,
               LISTAGG(ucc.column_name, ', ') WITHIN GROUP (ORDER BY ucc.position) as columns
        FROM user_constraints uc
        JOIN user_cons_columns ucc ON uc.constraint_name = ucc.constraint_name
        WHERE uc.constraint_type = 'P'
        GROUP BY uc.table_name, uc.constraint_name
        """
        cursor.execute(pk_query)
        primary_keys = cursor.fetchall()

        # 4. Foreign Keys
        fk_query = """
        SELECT a.table_name as child_table, a.constraint_name,
               LISTAGG(c.column_name, ', ') WITHIN GROUP (ORDER BY c.position) as child_columns,
               b.table_name as parent_table,
               LISTAGG(d.column_name, ', ') WITHIN GROUP (ORDER BY d.position) as parent_columns
        FROM user_constraints a
        JOIN user_constraints b ON a.r_constraint_name = b.constraint_name
        JOIN user_cons_columns c ON a.constraint_name = c.constraint_name
        JOIN user_cons_columns d ON b.constraint_name = d.constraint_name
        WHERE a.constraint_type = 'R'
        GROUP BY a.table_name, a.constraint_name, b.table_name
        """
        cursor.execute(fk_query)
        foreign_keys = cursor.fetchall()

        # 5. 인덱스 정보
        idx_query = """
        SELECT i.table_name, i.index_name, i.index_type, i.uniqueness,
               LISTAGG(ic.column_name, ', ') WITHIN GROUP (ORDER BY ic.column_position) as columns
        FROM user_indexes i
        JOIN user_ind_columns ic ON i.index_name = ic.index_name
        WHERE i.index_type != 'LOB'
        GROUP BY i.table_name, i.index_name, i.index_type, i.uniqueness
        """
        cursor.execute(idx_query)
        indexes = cursor.fetchall()

        # 데이터 구조화
        self.db_schema = {
            'tables': [dict(zip(['name', 'rows', 'last_analyzed', 'tablespace'], row)) for row in tables],
            'columns': [dict(zip(['table_name', 'column_name', 'data_type', 'data_length', 'nullable', 'column_id', 'default_length', 'data_default'], row)) for row in columns],
            'primary_keys': [dict(zip(['table_name', 'constraint_name', 'columns'], row)) for row in primary_keys],
            'foreign_keys': [dict(zip(['child_table', 'constraint_name', 'child_columns', 'parent_table', 'parent_columns'], row)) for row in foreign_keys],
            'indexes': [dict(zip(['table_name', 'index_name', 'index_type', 'uniqueness', 'columns'], row)) for row in indexes]
        }

        print(f"✓ 스키마 정보 수집 완료:")
        print(f"  - 테이블: {len(tables)}개")
        print(f"  - 컬럼: {len(columns)}개")
        print(f"  - Primary Key: {len(primary_keys)}개")
        print(f"  - Foreign Key: {len(foreign_keys)}개")
        print(f"  - 인덱스: {len(indexes)}개")

        cursor.close()
        return True

    def sample_table_data(self, table_name, sample_size=10):
        """테이블 샘플 데이터 추출"""
        cursor = self.connection.cursor()

        try:
            # 샘플 데이터 조회
            query = f"SELECT * FROM {table_name} WHERE ROWNUM <= {sample_size}"
            cursor.execute(query)

            # 컬럼 이름 가져오기
            columns = [desc[0] for desc in cursor.description]
            rows = cursor.fetchall()

            # DataFrame으로 변환
            if rows:
                df = pd.DataFrame(rows, columns=columns)
                return df.to_dict('records')
            else:
                return []

        except Exception as e:
            print(f"⚠️ {table_name} 데이터 샘플링 실패: {e}")
            return []
        finally:
            cursor.close()

    def generate_training_content(self):
        """GPT 학습용 컨텐츠 생성"""
        print("📝 GPT 학습용 컨텐츠 생성 중...")

        training_content = []

        # 1. 데이터베이스 개요
        overview = f"""
=== ORACLE 데이터베이스 스키마 정보 ({DB_USERNAME}@{DB_SERVICE_NAME}) ===

이 데이터베이스는 {len(self.db_schema['tables'])}개의 테이블로 구성되어 있으며,
주요 구성요소는 다음과 같습니다:
- 테이블: {len(self.db_schema['tables'])}개
- Primary Key 제약조건: {len(self.db_schema['primary_keys'])}개
- Foreign Key 관계: {len(self.db_schema['foreign_keys'])}개
- 인덱스: {len(self.db_schema['indexes'])}개
"""
        training_content.append(overview)

        # 2. 테이블별 상세 정보
        table_columns = defaultdict(list)
        for col in self.db_schema['columns']:
            table_columns[col['table_name']].append(col)

        for table in self.db_schema['tables']:
            table_name = table['name']
            columns = table_columns[table_name]

            # Primary Key 찾기
            pk_info = next((pk for pk in self.db_schema['primary_keys'] if pk['table_name'] == table_name), None)

            # Foreign Key 찾기
            fk_info = [fk for fk in self.db_schema['foreign_keys'] if fk['child_table'] == table_name or fk['parent_table'] == table_name]

            # 인덱스 찾기
            idx_info = [idx for idx in self.db_schema['indexes'] if idx['table_name'] == table_name]

            table_desc = f"""
=== 테이블: {table_name} ===
행 수: {table['rows'] or '알 수 없음'}
마지막 분석: {table['last_analyzed'] or '없음'}

컬럼 정보:"""

            for col in columns:
                null_info = "NULL 허용" if col['nullable'] == 'Y' else "NOT NULL"
                table_desc += f"\n  - {col['column_name']}: {col['data_type']}({col['data_length']}) {null_info}"

            if pk_info:
                table_desc += f"\n\nPrimary Key: {pk_info['columns']}"

            if fk_info:
                table_desc += f"\n\nForeign Key 관계:"
                for fk in fk_info:
                    if fk['child_table'] == table_name:
                        table_desc += f"\n  → {fk['parent_table']}.{fk['parent_columns']} 참조"
                    else:
                        table_desc += f"\n  ← {fk['child_table']}.{fk['child_columns']}에서 참조됨"

            if idx_info:
                table_desc += f"\n\n인덱스:"
                for idx in idx_info:
                    table_desc += f"\n  - {idx['index_name']}: {idx['columns']} ({idx['index_type']}, {idx['uniqueness']})"

            # 샘플 데이터 추가
            sample_data = self.sample_table_data(table_name, 5)
            if sample_data:
                table_desc += f"\n\n샘플 데이터 (최대 5행):"
                for i, row in enumerate(sample_data[:5], 1):
                    table_desc += f"\n  행 {i}: {dict(row)}"

            training_content.append(table_desc)

        # 3. 관계 다이어그램
        relationships = """
=== 테이블 관계도 ===

주요 테이블 관계:"""

        relationship_map = defaultdict(list)
        for fk in self.db_schema['foreign_keys']:
            relationship_map[fk['parent_table']].append(fk['child_table'])

        for parent, children in relationship_map.items():
            relationships += f"\n\n{parent} (부모)"
            for child in children:
                relationships += f"\n  └── {child}"

        training_content.append(relationships)

        return training_content

    def create_gpt_training_sessions(self):
        """GPT 모델에 데이터베이스 정보 학습시키기"""
        print("🤖 GPT-OSS-20B에 데이터베이스 정보 주입 중...")

        training_content = self.generate_training_content()

        # 각 섹션별로 GPT에게 학습시키기
        for i, content in enumerate(training_content, 1):
            print(f"📚 섹션 {i}/{len(training_content)} 학습 중...")

            # 시스템 메시지와 함께 정보 제공
            messages = [
                {
                    'role': 'system',
                    'content': f'''당신은 Oracle 데이터베이스 전문가입니다.
                    다음 데이터베이스 정보를 기억하고, 향후 이 데이터베이스에 대한 질문에 정확히 답변할 수 있도록 학습하세요.
                    데이터베이스 정보: {DB_USERNAME}@{DB_SERVICE_NAME}'''
                },
                {
                    'role': 'user',
                    'content': f'다음 데이터베이스 정보를 학습해주세요:\n\n{content}'
                }
            ]

            try:
                response = ollama.chat(
                    model='gpt-oss:20b',
                    messages=messages
                )
                print(f"✓ 섹션 {i} 학습 완료")

                # 학습 결과 저장
                self.training_data.append({
                    'section': i,
                    'content': content,
                    'response': response['message']['content']
                })

            except Exception as e:
                print(f"❌ 섹션 {i} 학습 실패: {e}")

    def test_knowledge(self):
        """학습된 내용 테스트"""
        print("\n🧪 학습 내용 테스트 중...")

        test_questions = [
            "이 데이터베이스에는 총 몇 개의 테이블이 있나요?",
            "NAVER_CAMPAIGNS 테이블의 구조를 설명해주세요.",
            "NAVER_ADGROUPS와 NAVER_CAMPAIGNS의 관계는 무엇인가요?",
            "가장 많은 외래키 관계를 가진 테이블은 무엇인가요?",
            "CAMPAIGN_MASTER 테이블에는 어떤 데이터가 들어있나요?"
        ]

        for i, question in enumerate(test_questions, 1):
            print(f"\n질문 {i}: {question}")

            messages = [
                {
                    'role': 'system',
                    'content': f'''당신은 {DB_USERNAME}@{DB_SERVICE_NAME} Oracle 데이터베이스의 전문가입니다.
                    이전에 학습한 데이터베이스 스키마와 데이터 정보를 바탕으로 정확하게 답변하세요.'''
                },
                {
                    'role': 'user',
                    'content': question
                }
            ]

            try:
                response = ollama.chat(
                    model='gpt-oss:20b',
                    messages=messages
                )
                print(f"답변: {response['message']['content']}")
            except Exception as e:
                print(f"❌ 질문 {i} 처리 실패: {e}")

    def save_training_results(self):
        """학습 결과 저장"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 스키마 정보 저장
        with open(f'oracle_schema_{timestamp}.json', 'w', encoding='utf-8') as f:
            json.dump(self.db_schema, f, ensure_ascii=False, indent=2, default=str)

        # 학습 데이터 저장
        with open(f'gpt_training_data_{timestamp}.json', 'w', encoding='utf-8') as f:
            json.dump(self.training_data, f, ensure_ascii=False, indent=2)

        # 텍스트 형태로도 저장
        with open(f'database_knowledge_{timestamp}.txt', 'w', encoding='utf-8') as f:
            for data in self.training_data:
                f.write(f"=== 섹션 {data['section']} ===\n")
                f.write(f"{data['content']}\n\n")
                f.write(f"GPT 응답:\n{data['response']}\n\n")
                f.write("="*80 + "\n\n")

        print(f"✓ 학습 결과 저장 완료:")
        print(f"  - oracle_schema_{timestamp}.json")
        print(f"  - gpt_training_data_{timestamp}.json")
        print(f"  - database_knowledge_{timestamp}.txt")

    def run_full_training(self):
        """전체 학습 프로세스 실행"""
        print("🚀 Oracle → GPT-OSS-20B 학습 프로세스 시작")
        print("="*60)

        if not self.connect_to_oracle():
            return False

        try:
            # 1. 스키마 추출
            print("\n1️⃣ 데이터베이스 스키마 추출...")
            self.extract_all_schemas()

            # 2. GPT 학습
            print("\n2️⃣ GPT-OSS-20B 모델 학습...")
            self.create_gpt_training_sessions()

            # 3. 학습 테스트
            print("\n3️⃣ 학습 결과 테스트...")
            self.test_knowledge()

            # 4. 결과 저장
            print("\n4️⃣ 결과 저장...")
            self.save_training_results()

            print("\n✅ 모든 프로세스 완료!")
            return True

        except Exception as e:
            print(f"\n❌ 프로세스 실행 중 오류: {e}")
            return False
        finally:
            if self.connection:
                self.connection.close()
                print("\n🔌 데이터베이스 연결 종료")

def main():
    trainer = OracleToGPTTrainer()
    trainer.run_full_training()

if __name__ == "__main__":
    main()
