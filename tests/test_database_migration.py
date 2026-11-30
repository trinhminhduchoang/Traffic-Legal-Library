import sqlite3
import tempfile
import unittest
from pathlib import Path
from database.db_manager import Database

class MigrationTests(unittest.TestCase):
    def test_v04_database_migrates_additively(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'legacy.db'
            con=sqlite3.connect(path)
            con.executescript('''
                CREATE TABLE documents(id INTEGER PRIMARY KEY AUTOINCREMENT,title TEXT NOT NULL,document_number TEXT DEFAULT '',issuing_body TEXT DEFAULT '',issue_date TEXT DEFAULT '',effective_date TEXT DEFAULT '',pdf_path TEXT NOT NULL,imported_at TEXT DEFAULT CURRENT_TIMESTAMP,status TEXT DEFAULT 'active');
                CREATE TABLE pages(id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL REFERENCES documents(id),page_number INTEGER NOT NULL,content TEXT NOT NULL DEFAULT '',UNIQUE(document_id,page_number));
                CREATE TABLE legal_units(id INTEGER PRIMARY KEY AUTOINCREMENT,document_id INTEGER NOT NULL REFERENCES documents(id),chapter TEXT DEFAULT '',article TEXT DEFAULT '',clause TEXT DEFAULT '',point TEXT DEFAULT '',heading TEXT DEFAULT '',content TEXT NOT NULL,start_page INTEGER DEFAULT 1);
                CREATE TABLE topics(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,description TEXT DEFAULT '');
                CREATE TABLE unit_topics(legal_unit_id INTEGER NOT NULL REFERENCES legal_units(id),topic_id INTEGER NOT NULL REFERENCES topics(id),source TEXT DEFAULT 'automatic',PRIMARY KEY(legal_unit_id,topic_id));
                INSERT INTO topics(name,description) VALUES('Vượt đèn đỏ','legacy');
            ''')
            con.commit();con.close()
            Database(path)
            con=sqlite3.connect(path)
            cols={r[1] for r in con.execute('PRAGMA table_info(legal_units)')}
            names={r[0] for r in con.execute('SELECT name FROM topics')}
            con.close()
            self.assertTrue({'footnote_refs','amendment_notes','amendment_status','legal_role'} <= cols)
            self.assertIn('Red-light violations',names)
            self.assertNotIn('Vượt đèn đỏ',names)


    def test_v10_database_migrates_additively_and_preserves_existing_content(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'v10.db'
            con = sqlite3.connect(path)
            con.executescript('''
                CREATE TABLE documents(
                    id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL,
                    document_number TEXT DEFAULT '', issuing_body TEXT DEFAULT '',
                    issue_date TEXT DEFAULT '', effective_date TEXT DEFAULT '',
                    pdf_path TEXT NOT NULL, imported_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    status TEXT DEFAULT 'active', legal_status TEXT DEFAULT 'unknown',
                    status_source TEXT DEFAULT '', status_checked_at TEXT DEFAULT ''
                );
                CREATE TABLE pages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    page_number INTEGER NOT NULL, content TEXT NOT NULL DEFAULT '',
                    UNIQUE(document_id,page_number)
                );
                CREATE TABLE legal_units(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                    chapter TEXT DEFAULT '', article TEXT DEFAULT '', clause TEXT DEFAULT '',
                    point TEXT DEFAULT '', heading TEXT DEFAULT '', content TEXT NOT NULL,
                    start_page INTEGER DEFAULT 1, end_page INTEGER DEFAULT 1,
                    unit_type TEXT DEFAULT 'article', footnote_refs TEXT DEFAULT '[]',
                    amendment_notes TEXT DEFAULT '[]', amendment_status TEXT DEFAULT 'none',
                    legal_role TEXT DEFAULT 'General rule / review',
                    legal_role_source TEXT DEFAULT 'unclassified',
                    classification_context TEXT DEFAULT 'direct',
                    classification_context_text TEXT DEFAULT ''
                );
                CREATE TABLE topics(id INTEGER PRIMARY KEY AUTOINCREMENT,name TEXT UNIQUE NOT NULL,description TEXT DEFAULT '');
                CREATE TABLE unit_topics(
                    legal_unit_id INTEGER NOT NULL REFERENCES legal_units(id),
                    topic_id INTEGER NOT NULL REFERENCES topics(id),
                    source TEXT DEFAULT 'automatic', review_status TEXT DEFAULT 'suggested',
                    reviewer_note TEXT DEFAULT '', reviewed_at TEXT,
                    PRIMARY KEY(legal_unit_id,topic_id)
                );
                INSERT INTO documents(title,document_number,pdf_path)
                    VALUES('Văn bản v1.0 còn nguyên','168/2024/NĐ-CP','C:/PDF/168.pdf');
                INSERT INTO pages(document_id,page_number,content)
                    VALUES(1,1,'Điều 6. Quy định được giữ nguyên từ v1.0');
                INSERT INTO legal_units(document_id,article,heading,content,start_page,end_page,unit_type)
                    VALUES(1,'Điều 6','Xử phạt','Điều 6. Nội dung cũ cần được bảo toàn',1,1,'article');
            ''')
            con.commit()
            con.close()

            migrated = Database(path)
            document = migrated.documents()[0]
            page = migrated.document_pages_with_metadata(document['id'])[0]
            unit = migrated.document_units(document['id'])[0]

            self.assertEqual(document['title'], 'Văn bản v1.0 còn nguyên')
            self.assertEqual(document['text_extraction_method'], 'text_layer')
            self.assertEqual(document['ocr_page_count'], 0)
            self.assertEqual(page['content'], 'Điều 6. Quy định được giữ nguyên từ v1.0')
            self.assertEqual(page['source_method'], 'text_layer')
            self.assertEqual(page['verification_status'], 'not_required')
            self.assertEqual(unit['content'], 'Điều 6. Nội dung cũ cần được bảo toàn')
            self.assertEqual(unit['source_method'], 'text_layer')
            self.assertEqual(unit['verification_status'], 'not_required')
            with migrated.session() as con:
                self.assertEqual(con.execute('PRAGMA integrity_check').fetchone()[0], 'ok')


if __name__=='__main__': unittest.main()
