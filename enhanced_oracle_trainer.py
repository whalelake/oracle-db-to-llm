#!/usr/bin/env python3
"""
코멘트 정보를 포함한 강화된 Oracle 데이터베이스 GPT 학습 시스템
"""
import oracledb
import pandas as pd
import json
import ollama
from collections import defaultdict
import os
from datetime import datetime
import glob

# 데이터베이스 연결 정보
DB_HOST = os.environ.get("DB_HOST", "localhost")
DB_PORT = int(os.environ.get("DB_PORT", "1521"))
DB_SERVICE_NAME = os.environ.get("DB_SERVICE_NAME", "ORCL")
DB_USERNAME = os.environ.get("DB_USERNAME")
DB_PASSWORD = os.environ.get("DB_PASSWORD")

# 코멘트 CSV 파일 경로 (예: ./data/Comments_*.csv)
COMMENTS_CSV_DIR = os.environ.get("COMMENTS_CSV_DIR", "./data")

class EnhancedOracleTrainer:
    def __init__(self):
        self.connection = None
        self.db_schema = {}
        self.comments_data = {}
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

    def load_comments_data(self):
        """Comments CSV 파일들 로드"""
        print("📋 코멘트 데이터 로딩 중...")

        csv_files = glob.glob(os.path.join(COMMENTS_CSV_DIR, "Comments_*.csv"))

        for csv_file in csv_files:
            try:
                # LEGEND 파일은 건너뛰기
                if 'LEGEND' in csv_file:
                    continue

                df = pd.read_csv(csv_file)

                # 컬럼명 정리
                if len(df.columns) >= 4:
                    df.columns = ['TABLE_NAME', 'TABLE_COMMENT', 'COLUMN_NAME', 'COLUMN_COMMENT'] + list(df.columns[4:])

                # 데이터 정리
                df = df.dropna(subset=['TABLE_NAME'])
                df['TABLE_COMMENT'] = df['TABLE_COMMENT'].fillna('')
                df['COLUMN_COMMENT'] = df['COLUMN_COMMENT'].fillna('')

                section_name = os.path.basename(csv_file).replace('Comments_', '').replace('.csv', '')
                self.comments_data[section_name] = df

                print(f"✓ {section_name}: {len(df)}행 로드됨")

            except Exception as e:
                print(f"❌ {csv_file} 로드 실패: {e}")

        total_rows = sum(len(df) for df in self.comments_data.values())
        print(f"✓ 총 {total_rows}개의 테이블/컬럼 코멘트 로드 완료")

    def extract_basic_schema(self):
        """기본 스키마 정보 추출"""
        cursor = self.connection.cursor()

        print("📊 기본 스키마 정보 수집 중...")

        # 테이블 정보
        tables_query = "SELECT table_name, num_rows, last_analyzed FROM user_tables ORDER BY table_name"
        cursor.execute(tables_query)
        tables = cursor.fetchall()

        # 컬럼 정보
        columns_query = """
        SELECT table_name, column_name, data_type, data_length, nullable, column_id
        FROM user_tab_columns
        ORDER BY table_name, column_id
        """
        cursor.execute(columns_query)
        columns = cursor.fetchall()

        # Primary Keys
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

        # Foreign Keys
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

        self.db_schema = {
            'tables': [dict(zip(['name', 'rows', 'last_analyzed'], row)) for row in tables],
            'columns': [dict(zip(['table_name', 'column_name', 'data_type', 'data_length', 'nullable', 'column_id'], row)) for row in columns],
            'primary_keys': [dict(zip(['table_name', 'constraint_name', 'columns'], row)) for row in primary_keys],
            'foreign_keys': [dict(zip(['child_table', 'constraint_name', 'child_columns', 'parent_table', 'parent_columns'], row)) for row in foreign_keys]
        }

        cursor.close()
        print(f"✓ 기본 스키마 정보 수집 완료: 테이블 {len(tables)}개, 컬럼 {len(columns)}개")

    def merge_schema_with_comments(self):
        """스키마 정보와 코멘트 데이터 병합"""
        print("🔗 스키마 정보와 코멘트 데이터 병합 중...")

        # 모든 코멘트 데이터를 하나로 합치기
        all_comments = pd.DataFrame()
        for section_name, df in self.comments_data.items():
            all_comments = pd.concat([all_comments, df], ignore_index=True)

        # 테이블별 코멘트 매핑
        table_comments = {}
        column_comments = {}

        for _, row in all_comments.iterrows():
            table_name = row['TABLE_NAME']
            table_comment = row['TABLE_COMMENT']
            column_name = row.get('COLUMN_NAME', '')
            column_comment = row.get('COLUMN_COMMENT', '')

            # 테이블 코멘트
            if table_comment and table_name not in table_comments:
                table_comments[table_name] = table_comment

            # 컬럼 코멘트
            if column_name and column_comment:
                key = f"{table_name}.{column_name}"
                column_comments[key] = column_comment

        self.db_schema['table_comments'] = table_comments
        self.db_schema['column_comments'] = column_comments

        print(f"✓ 병합 완료: 테이블 코멘트 {len(table_comments)}개, 컬럼 코멘트 {len(column_comments)}개")

    def generate_enhanced_training_content(self):
        """강화된 학습 컨텐츠 생성"""
        print("📝 강화된 GPT 학습용 컨텐츠 생성 중...")

        training_content = []

        # 1. 데이터베이스 개요 (코멘트 포함)
        overview = f"""
=== Oracle 데이터베이스 완전 가이드 ===
데이터베이스: {DB_USERNAME}@{DB_SERVICE_NAME}

📊 데이터베이스 구성:
- 전체 테이블: {len(self.db_schema['tables'])}개
- 테이블 설명: {len(self.db_schema['table_comments'])}개
- 컬럼 설명: {len(self.db_schema['column_comments'])}개
- Primary Keys: {len(self.db_schema['primary_keys'])}개
- Foreign Keys: {len(self.db_schema['foreign_keys'])}개
"""
        training_content.append(overview)

        # 2. 섹션별 상세 설명
        for section_code, df in self.comments_data.items():
            section_content = self.generate_section_content(section_code, section_code)
            training_content.append(section_content)

        # 3. 테이블 관계도
        relationships_content = self.generate_relationships_content()
        training_content.append(relationships_content)

        return training_content

    def generate_section_content(self, section_code, section_name):
        """섹션별 상세 컨텐츠 생성"""
        content = f"\n=== {section_name} ({section_code}) ===\n"

        df = self.comments_data[section_code]

        # 해당 섹션의 테이블들 그룹화
        tables_in_section = df['TABLE_NAME'].unique()

        for table_name in tables_in_section:
            table_rows = df[df['TABLE_NAME'] == table_name]

            # 테이블 설명
            table_comment = table_rows['TABLE_COMMENT'].iloc[0] if len(table_rows) > 0 else ''
            content += f"\n📋 테이블: {table_name}\n"
            if table_comment:
                content += f"설명: {table_comment}\n"

            # 스키마에서 해당 테이블의 기본 정보 가져오기
            table_info = next((t for t in self.db_schema['tables'] if t['name'] == table_name), None)
            if table_info:
                content += f"행 수: {table_info['rows'] or '알 수 없음'}\n"

            # Primary Key 정보
            pk_info = next((pk for pk in self.db_schema['primary_keys'] if pk['table_name'] == table_name), None)
            if pk_info:
                content += f"Primary Key: {pk_info['columns']}\n"

            # 컬럼별 상세 정보
            content += "\n🔹 컬럼 정보:\n"

            # 스키마에서 컬럼 정보 가져오기
            table_columns = [col for col in self.db_schema['columns'] if col['table_name'] == table_name]

            for col in sorted(table_columns, key=lambda x: x['column_id']):
                column_name = col['column_name']
                data_type = col['data_type']
                data_length = col['data_length']
                nullable = "NULL 허용" if col['nullable'] == 'Y' else "NOT NULL"

                content += f"  • {column_name}: {data_type}({data_length}) {nullable}"

                # 코멘트에서 해당 컬럼 설명 찾기
                column_comment_row = table_rows[table_rows['COLUMN_NAME'] == column_name]
                if len(column_comment_row) > 0:
                    comment = column_comment_row['COLUMN_COMMENT'].iloc[0]
                    if pd.notna(comment) and comment.strip():
                        content += f" - {comment}"

                content += "\n"

            # Foreign Key 관계
            fk_info = [fk for fk in self.db_schema['foreign_keys']
                      if fk['child_table'] == table_name or fk['parent_table'] == table_name]

            if fk_info:
                content += "\n🔗 관계:\n"
                for fk in fk_info:
                    if fk['child_table'] == table_name:
                        content += f"  → {fk['parent_table']}.{fk['parent_columns']} 참조\n"
                    else:
                        content += f"  ← {fk['child_table']}.{fk['child_columns']}에서 참조됨\n"

            content += "\n" + "-" * 50 + "\n"

        return content

    def generate_relationships_content(self):
        """테이블 관계 다이어그램 생성"""
        content = """
=== 시스템 테이블 관계도 ===

🔗 주요 관계:
"""

        # Foreign Key 관계를 그룹화
        relationship_map = defaultdict(list)
        for fk in self.db_schema['foreign_keys']:
            relationship_map[fk['parent_table']].append({
                'child': fk['child_table'],
                'parent_cols': fk['parent_columns'],
                'child_cols': fk['child_columns']
            })

        for parent, children in relationship_map.items():
            if len(children) > 0:
                content += f"\n📦 {parent}\n"
                for child_info in children:
                    content += f"   └── {child_info['child']} ({parent}.{child_info['parent_cols']} ← {child_info['child']}.{child_info['child_cols']})\n"

        return content

    def train_enhanced_gpt(self):
        """강화된 데이터로 GPT 학습"""
        print("🤖 GPT-OSS-20B에 강화된 데이터베이스 정보 학습 중...")

        training_content = self.generate_enhanced_training_content()

        for i, content in enumerate(training_content, 1):
            print(f"📚 섹션 {i}/{len(training_content)} 학습 중...")

            messages = [
                {
                    'role': 'system',
                    'content': f'''당신은 Oracle 데이터베이스의 최고 전문가입니다.
                    데이터베이스 정보: {DB_USERNAME}@{DB_SERVICE_NAME}

                    다음 상세한 정보를 완전히 기억하고, 향후 이 시스템에 대한 질문에 정확하고 실용적으로 답변하세요.
                    특히 각 테이블과 컬럼의 비즈니스 의미를 깊이 이해하고 설명할 수 있어야 합니다.'''
                },
                {
                    'role': 'user',
                    'content': f'다음 데이터베이스 정보를 완전히 학습하고 기억해주세요:\n\n{content}'
                }
            ]

            try:
                response = ollama.chat(
                    model='gpt-oss:20b',
                    messages=messages
                )
                print(f"✓ 섹션 {i} 학습 완료")

                self.training_data.append({
                    'section': i,
                    'content': content,
                    'response': response['message']['content']
                })

            except Exception as e:
                print(f"❌ 섹션 {i} 학습 실패: {e}")

    def test_enhanced_knowledge(self):
        """강화된 학습 내용 테스트"""
        print("\n🧪 강화된 학습 내용 테스트 중...")

        test_questions = [
            "데이터베이스의 전체적인 구조와 주요 기능을 설명해주세요.",
            "ORDER 테이블의 구조를 설명해주세요.",
            "회원이 서비스를 예약하는 전체 프로세스를 데이터베이스 관점에서 설명해주세요.",
            "MEMBER 테이블의 ID 컬럼이 참조되는 모든 테이블을 나열해주세요.",
            "결제 실패가 발생했을 때 관련 데이터는 어느 테이블에서 확인할 수 있나요?"
        ]

        for i, question in enumerate(test_questions, 1):
            print(f"\n❓ 질문 {i}: {question}")

            messages = [
                {
                    'role': 'system',
                    'content': f'''당신은 {DB_USERNAME}@{DB_SERVICE_NAME} Oracle 데이터베이스의 최고 전문가입니다.
                    이전에 학습한 모든 테이블, 컬럼, 관계, 그리고 비즈니스 로직을 바탕으로 정확하고 실용적으로 답변하세요.'''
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
                print(f"💡 답변: {response['message']['content']}")
            except Exception as e:
                print(f"❌ 질문 {i} 처리 실패: {e}")

    def save_enhanced_results(self):
        """강화된 학습 결과 저장"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

        # 전체 스키마 정보 저장 (코멘트 포함)
        with open(f'enhanced_schema_{timestamp}.json', 'w', encoding='utf-8') as f:
            json.dump(self.db_schema, f, ensure_ascii=False, indent=2, default=str)

        # 학습 데이터 저장
        with open(f'enhanced_training_{timestamp}.json', 'w', encoding='utf-8') as f:
            json.dump(self.training_data, f, ensure_ascii=False, indent=2)

        # 강화된 지식베이스 저장
        with open(f'db_knowledge_{timestamp}.txt', 'w', encoding='utf-8') as f:
            f.write("데이터베이스 완전 가이드\n")
            f.write("=" * 50 + "\n\n")

            for data in self.training_data:
                f.write(f"=== 섹션 {data['section']} ===\n")
                f.write(f"{data['content']}\n\n")
                f.write(f"GPT 학습 확인:\n{data['response']}\n\n")
                f.write("="*80 + "\n\n")

        print(f"\n✅ 강화된 학습 결과 저장 완료:")
        print(f"  📄 enhanced_schema_{timestamp}.json - 전체 스키마 + 코멘트")
        print(f"  🤖 enhanced_training_{timestamp}.json - GPT 학습 데이터")
        print(f"  📖 db_knowledge_{timestamp}.txt - 완전 가이드")

    def run_enhanced_training(self):
        """강화된 전체 학습 프로세스 실행"""
        print("🚀 Oracle 데이터베이스 → GPT-OSS-20B 강화 학습 시작")
        print("=" * 70)

        if not self.connect_to_oracle():
            return False

        try:
            # 1. 코멘트 데이터 로드
            print("\n1️⃣ 코멘트 데이터 로딩...")
            self.load_comments_data()

            # 2. 기본 스키마 추출
            print("\n2️⃣ 기본 스키마 정보 추출...")
            self.extract_basic_schema()

            # 3. 스키마와 코멘트 병합
            print("\n3️⃣ 스키마 정보와 코멘트 병합...")
            self.merge_schema_with_comments()

            # 4. 강화된 GPT 학습
            print("\n4️⃣ GPT-OSS-20B 강화 학습...")
            self.train_enhanced_gpt()

            # 5. 학습 테스트
            print("\n5️⃣ 강화된 학습 결과 테스트...")
            self.test_enhanced_knowledge()

            # 6. 결과 저장
            print("\n6️⃣ 강화된 결과 저장...")
            self.save_enhanced_results()

            print("\n🎉 데이터베이스 완전 학습 완료!")
            return True

        except Exception as e:
            print(f"\n❌ 강화 학습 중 오류: {e}")
            return False
        finally:
            if self.connection:
                self.connection.close()
                print("\n🔌 데이터베이스 연결 종료")

def main():
    trainer = EnhancedOracleTrainer()
    trainer.run_enhanced_training()

if __name__ == "__main__":
    main()
