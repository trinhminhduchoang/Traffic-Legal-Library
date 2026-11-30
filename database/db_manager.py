import sqlite3
import json
from contextlib import contextmanager
from config import DB_PATH

class Database:
    def __init__(self, path=DB_PATH):
        self.path = str(path)
        self.initialize()

    def connect(self):
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA foreign_keys=ON")
        return con

    @contextmanager
    def session(self):
        con = self.connect()
        try:
            with con:
                yield con
        finally:
            con.close()

    def initialize(self):
        with self.session() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS documents(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL, document_number TEXT DEFAULT '',
                issuing_body TEXT DEFAULT '', issue_date TEXT DEFAULT '',
                effective_date TEXT DEFAULT '', pdf_path TEXT NOT NULL,
                imported_at TEXT DEFAULT CURRENT_TIMESTAMP, status TEXT DEFAULT 'active',
                text_extraction_method TEXT DEFAULT 'text_layer',
                ocr_page_count INTEGER DEFAULT 0,
                ocr_avg_confidence REAL,
                ocr_review_status TEXT DEFAULT 'not_required'
            );
            CREATE TABLE IF NOT EXISTS pages(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL, content TEXT NOT NULL DEFAULT '',
                source_method TEXT DEFAULT 'text_layer', ocr_engine TEXT DEFAULT '',
                ocr_confidence REAL, verification_status TEXT DEFAULT 'not_required',
                UNIQUE(document_id,page_number)
            );
            CREATE TABLE IF NOT EXISTS legal_units(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                chapter TEXT DEFAULT '', article TEXT DEFAULT '', clause TEXT DEFAULT '',
                point TEXT DEFAULT '', heading TEXT DEFAULT '', content TEXT NOT NULL,
                start_page INTEGER DEFAULT 1,
                end_page INTEGER DEFAULT 1,
                unit_type TEXT DEFAULT 'article',
                footnote_refs TEXT DEFAULT '[]',
                amendment_notes TEXT DEFAULT '[]',
                amendment_status TEXT DEFAULT 'none',
                legal_role TEXT DEFAULT 'General rule / review',
                legal_role_source TEXT DEFAULT 'unclassified',
                classification_context TEXT DEFAULT 'direct',
                classification_context_text TEXT DEFAULT '',
                source_method TEXT DEFAULT 'text_layer',
                verification_status TEXT DEFAULT 'not_required'
            );
            CREATE TABLE IF NOT EXISTS topics(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT UNIQUE NOT NULL, description TEXT DEFAULT ''
            );
            CREATE TABLE IF NOT EXISTS unit_topics(
                legal_unit_id INTEGER NOT NULL REFERENCES legal_units(id) ON DELETE CASCADE,
                topic_id INTEGER NOT NULL REFERENCES topics(id) ON DELETE CASCADE,
                source TEXT DEFAULT 'automatic',
                review_status TEXT DEFAULT 'suggested',
                reviewer_note TEXT DEFAULT '',
                reviewed_at TEXT,
                PRIMARY KEY(legal_unit_id,topic_id)
            );
            """)
            # Additive migration for databases created by v0.4.
            columns = {r["name"] for r in con.execute("PRAGMA table_info(legal_units)")}
            if "end_page" not in columns:
                con.execute("ALTER TABLE legal_units ADD COLUMN end_page INTEGER DEFAULT 1")
            if "unit_type" not in columns:
                con.execute("ALTER TABLE legal_units ADD COLUMN unit_type TEXT DEFAULT 'article'")
            for column, declaration in [("footnote_refs", "TEXT DEFAULT '[]'"),
                                        ("amendment_notes", "TEXT DEFAULT '[]'"),
                                        ("amendment_status", "TEXT DEFAULT 'none'"),
                                        ("legal_role", "TEXT DEFAULT 'General rule / review'")]:
                if column not in columns:
                    con.execute(f"ALTER TABLE legal_units ADD COLUMN {column} {declaration}")

            # Migrate legacy topic labels to stable identifiers; the UI translates them to Vietnamese.
            legacy_names = {
                "Vượt đèn đỏ": "Red-light violations", "Đi ngược chiều": "Wrong-way driving",
                "Quá tốc độ": "Speed limits", "Nồng độ cồn": "Alcohol limits",
                "Mũ bảo hiểm": "Helmet requirements", "Sử dụng điện thoại": "Mobile phone use",
                "Dừng, đỗ xe": "Stopping and parking", "Giấy phép lái xe": "Driving licences",
                "Tín hiệu giao thông": "Traffic signals and signs"
            }
            for old, new_name in legacy_names.items():
                old_row = con.execute("SELECT id FROM topics WHERE name=?", (old,)).fetchone()
                new_row = con.execute("SELECT id FROM topics WHERE name=?", (new_name,)).fetchone()
                if old_row and new_row:
                    con.execute("INSERT OR IGNORE INTO unit_topics(legal_unit_id,topic_id,source) SELECT legal_unit_id,?,source FROM unit_topics WHERE topic_id=?", (new_row[0], old_row[0]))
                    con.execute("DELETE FROM topics WHERE id=?", (old_row[0],))
                elif old_row:
                    con.execute("UPDATE topics SET name=? WHERE id=?", (new_name, old_row[0]))
            defaults = [
                ("Red-light violations", "Quy định về việc chấp hành tín hiệu đèn giao thông."),
                ("Wrong-way driving", "Quy định về chiều lưu thông và đường một chiều."),
                ("Speed limits", "Quy định về tốc độ và khoảng cách an toàn."),
                ("Alcohol limits", "Quy định về nồng độ cồn đối với người điều khiển phương tiện."),
                ("Helmet requirements", "Quy định về đội mũ bảo hiểm khi tham gia giao thông."),
                ("Mobile phone use", "Quy định về sử dụng điện thoại và thiết bị điện tử khi điều khiển xe."),
                ("Stopping and parking", "Quy định về dừng xe và đỗ xe."),
                ("Driving licences", "Quy định về giấy phép lái xe và điều kiện điều khiển phương tiện."),
                ("Traffic signals and signs", "Quy định về tín hiệu, biển báo và vạch kẻ đường.")
            ]
            con.executemany("INSERT OR IGNORE INTO topics(name,description) VALUES(?,?)", defaults)
            # v0.7 review tables. Existing automatic links remain suggestions, never verified by migration.
            unit_topic_cols = {r["name"] for r in con.execute("PRAGMA table_info(unit_topics)")}
            for column, declaration in [("review_status", "TEXT DEFAULT 'suggested'"),
                                        ("reviewer_note", "TEXT DEFAULT ''"), ("reviewed_at", "TEXT")]:
                if column not in unit_topic_cols:
                    con.execute(f"ALTER TABLE unit_topics ADD COLUMN {column} {declaration}")
            legal_cols = {r["name"] for r in con.execute("PRAGMA table_info(legal_units)")}
            for column, declaration in [("legal_role_source", "TEXT DEFAULT 'unclassified'"),
                                        ("classification_context", "TEXT DEFAULT 'direct'"),
                                        ("classification_context_text", "TEXT DEFAULT ''")]:
                if column not in legal_cols:
                    con.execute(f"ALTER TABLE legal_units ADD COLUMN {column} {declaration}")
            con.executescript("""
            CREATE TABLE IF NOT EXISTS amendment_reviews(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                legal_unit_id INTEGER REFERENCES legal_units(id) ON DELETE CASCADE,
                footnote_reference TEXT DEFAULT '', note_text TEXT NOT NULL,
                status TEXT DEFAULT 'pending', source_reference TEXT DEFAULT '',
                effective_date TEXT DEFAULT '', reviewer_note TEXT DEFAULT '',
                reviewed_at TEXT, UNIQUE(document_id, legal_unit_id, footnote_reference, note_text)
            );
            CREATE TABLE IF NOT EXISTS provision_amendments(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_unit_id INTEGER NOT NULL REFERENCES legal_units(id) ON DELETE CASCADE,
                target_unit_id INTEGER NOT NULL REFERENCES legal_units(id) ON DELETE CASCADE,
                action TEXT NOT NULL CHECK(action IN ('amends','replaces','supplements','repeals')),
                status TEXT NOT NULL DEFAULT 'pending' CHECK(status IN ('pending','verified','rejected')),
                evidence TEXT NOT NULL DEFAULT '',
                source_reference TEXT NOT NULL DEFAULT '',
                effective_date TEXT NOT NULL DEFAULT '',
                reviewer_note TEXT NOT NULL DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT,
                UNIQUE(source_unit_id,target_unit_id,action)
            );
            CREATE TABLE IF NOT EXISTS legal_summaries(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                legal_unit_id INTEGER NOT NULL UNIQUE REFERENCES legal_units(id) ON DELETE CASCADE,
                summary TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'draft' CHECK(status IN ('draft','verified','rejected')),
                source_reference TEXT NOT NULL DEFAULT '',
                reviewer_name TEXT NOT NULL DEFAULT '',
                reviewer_note TEXT NOT NULL DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                reviewed_at TEXT
            );
            CREATE TABLE IF NOT EXISTS search_history(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                query TEXT NOT NULL,
                match_mode TEXT NOT NULL DEFAULT 'all',
                searched_at TEXT DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS saved_search_results(
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
                unit_id INTEGER REFERENCES legal_units(id) ON DELETE CASCADE,
                page_number INTEGER NOT NULL DEFAULT 1,
                citation TEXT NOT NULL,
                excerpt TEXT NOT NULL DEFAULT '',
                note TEXT NOT NULL DEFAULT '',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(document_id,unit_id,page_number,citation)
            );
            """)
            document_cols = {r["name"] for r in con.execute("PRAGMA table_info(documents)")}
            for column, declaration in [
                ("text_extraction_method", "TEXT DEFAULT 'text_layer'"),
                ("ocr_page_count", "INTEGER DEFAULT 0"),
                ("ocr_avg_confidence", "REAL"),
                ("ocr_review_status", "TEXT DEFAULT 'not_required'"),
            ]:
                if column not in document_cols:
                    con.execute(f"ALTER TABLE documents ADD COLUMN {column} {declaration}")
            page_cols = {r["name"] for r in con.execute("PRAGMA table_info(pages)")}
            for column, declaration in [
                ("source_method", "TEXT DEFAULT 'text_layer'"),
                ("ocr_engine", "TEXT DEFAULT ''"),
                ("ocr_confidence", "REAL"),
                ("verification_status", "TEXT DEFAULT 'not_required'"),
            ]:
                if column not in page_cols:
                    con.execute(f"ALTER TABLE pages ADD COLUMN {column} {declaration}")
            legal_cols = {r["name"] for r in con.execute("PRAGMA table_info(legal_units)")}
            for column, declaration in [
                ("source_method", "TEXT DEFAULT 'text_layer'"),
                ("verification_status", "TEXT DEFAULT 'not_required'"),
            ]:
                if column not in legal_cols:
                    con.execute(f"ALTER TABLE legal_units ADD COLUMN {column} {declaration}")
            document_cols = {r["name"] for r in con.execute("PRAGMA table_info(documents)")}
            for column, declaration in [("legal_status", "TEXT DEFAULT 'unknown'"),
                                        ("status_source", "TEXT DEFAULT ''"),
                                        ("status_checked_at", "TEXT DEFAULT ''")]:
                if column not in document_cols:
                    con.execute(f"ALTER TABLE documents ADD COLUMN {column} {declaration}")
            # Seed pending amendment candidates from parsed notes without asserting legal effect.
            rows = con.execute("SELECT id,document_id,amendment_notes,footnote_refs FROM legal_units WHERE amendment_notes IS NOT NULL AND amendment_notes NOT IN ('','[]')").fetchall()
            for row in rows:
                try: notes = json.loads(row["amendment_notes"] or "[]")
                except (TypeError, ValueError): notes = []
                try: refs = json.loads(row["footnote_refs"] or "[]")
                except (TypeError, ValueError): refs = []
                for i, note in enumerate(notes):
                    if isinstance(note, dict):
                        ref, content = str(note.get("reference", "")), str(note.get("text", ""))
                    else:
                        ref, content = (str(refs[i]) if i < len(refs) else ""), str(note)
                    if content.strip():
                        con.execute("INSERT OR IGNORE INTO amendment_reviews(document_id,legal_unit_id,footnote_reference,note_text) VALUES(?,?,?,?)", (row["document_id"], row["id"], ref, content))
            self._ensure_search_index(con)

    def _ensure_search_index(self, con):
        """Create and initialize the local full-text index when SQLite FTS5 is available."""
        try:
            index_existed = con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='legal_search_fts'").fetchone() is not None
            create_sql = """CREATE VIRTUAL TABLE IF NOT EXISTS legal_search_fts USING fts5(
                entity_type UNINDEXED, entity_id UNINDEXED, document_id UNINDEXED,
                unit_type UNINDEXED, title, document_number, heading,
                chapter, article, clause, point, content, normalized,
                tokenize='unicode61 remove_diacritics 2'
            )"""
            con.execute(create_sql)
            columns = {row[1] for row in con.execute("PRAGMA table_info(legal_search_fts)")}
            if 'normalized' not in columns:
                con.execute("DROP TABLE legal_search_fts")
                con.execute(create_sql)
            con.execute("CREATE TABLE IF NOT EXISTS search_index_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            row = con.execute("SELECT value FROM search_index_meta WHERE key='version'").fetchone()
            if not index_existed or not row or row[0] != '2':
                self._refresh_search_index(con)
                con.execute("INSERT INTO search_index_meta(key,value) VALUES('version','2') ON CONFLICT(key) DO UPDATE SET value='2'")
            self.fts5_available = True
        except sqlite3.OperationalError:
            # Older SQLite builds can still use the LIKE fallback in search_advanced.
            self.fts5_available = False

    @staticmethod
    def _normalize_search_text(value):
        """Normalize Vietnamese search text while leaving source legal text untouched."""
        import unicodedata
        text = str(value or '').replace('Đ', 'D').replace('đ', 'd').casefold()
        return ''.join(ch for ch in unicodedata.normalize('NFD', text)
                       if unicodedata.category(ch) != 'Mn')

    def _refresh_search_index(self, con):
        """Rebuild the FTS index; normalized text is auxiliary, source text remains unchanged."""
        con.execute("DELETE FROM legal_search_fts")
        units = con.execute("""SELECT u.id,u.document_id,u.unit_type,d.title,d.document_number,
            u.heading,u.chapter,u.article,u.clause,u.point,u.content
            FROM legal_units u JOIN documents d ON d.id=u.document_id""").fetchall()
        pages = con.execute("""SELECT p.id,p.document_id,d.title,d.document_number,
            p.page_number,p.content FROM pages p JOIN documents d ON d.id=p.document_id""").fetchall()
        entries = []
        for row in units:
            values = ['unit',str(row['id']),str(row['document_id']),row['unit_type'],
                      row['title'],row['document_number'],row['heading'],row['chapter'],
                      row['article'],row['clause'],row['point'],row['content']]
            values.append(self._normalize_search_text(' '.join(str(v or '') for v in values[4:])))
            entries.append(tuple(values))
        for row in pages:
            heading = 'Trang ' + str(row['page_number'])
            values = ['page',str(row['id']),str(row['document_id']),'page',row['title'],
                      row['document_number'],heading,'','','','',row['content']]
            values.append(self._normalize_search_text(' '.join(str(v or '') for v in values[4:])))
            entries.append(tuple(values))
        con.executemany("""INSERT INTO legal_search_fts(
            entity_type,entity_id,document_id,unit_type,title,document_number,
            heading,chapter,article,clause,point,content,normalized
        ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""", entries)

    @staticmethod
    def _search_reference(query):
        """Extract explicit Vietnamese legal coordinates from a search query."""
        import re
        remaining = query
        refs = {}
        match = re.search(r"\bđiều\s*(\d+[a-z]?)(?:\s*\(\s*(\d+)\s*\))?(?:\s*\(\s*([a-zđ])\s*\))?", remaining, flags=re.IGNORECASE)
        if match:
            refs['article'] = match.group(1)
            if match.group(2): refs['clause'] = match.group(2)
            if match.group(3): refs['point'] = match.group(3).lower()
            remaining = remaining[:match.start()] + " " + remaining[match.end():]
        match = re.search(r"\bkhoản\s*(\d+)", remaining, flags=re.IGNORECASE)
        if match:
            refs.setdefault('clause', match.group(1))
            remaining = remaining[:match.start()] + " " + remaining[match.end():]
        match = re.search(r"\bđiểm\s*([a-zđ])\b", remaining, flags=re.IGNORECASE)
        if match:
            refs.setdefault('point', match.group(1).lower())
            remaining = remaining[:match.start()] + " " + remaining[match.end():]
        # Also accept compact citations such as Điều 11(4)(c).
        return refs, remaining.strip()

    @staticmethod
    def _fts_expression(text, match_mode='all'):
        import re
        text = Database._normalize_search_text(text)
        tokens = re.findall(r"[\w]+", text, flags=re.UNICODE)
        if not tokens:
            return ''
        if match_mode == 'phrase':
            phrase = " ".join(tokens).replace('"', '""')
            return f'"{phrase}"'
        operator = ' OR ' if match_mode == 'any' else ' AND '
        return operator.join('"' + token.replace('"', '""') + '"' for token in tokens)

    def search_advanced(self, query='', match_mode='all', document_id=None,
                        topic_id=None, unit_type=None, legal_role=None,
                        include_suggested=False, limit=100):
        """Search legal units first, then fall back to page text when no unit matches."""
        query = (query or '').strip()
        if match_mode not in ('all', 'any', 'phrase'):
            raise ValueError('Chế độ khớp tìm kiếm không hợp lệ')
        refs, text_query = self._search_reference(query)
        expression = self._fts_expression(text_query, match_mode)
        if not expression and not refs and not (document_id or topic_id or unit_type or legal_role):
            return []

        filters = []
        params = []
        if document_id:
            filters.append('CAST(f.document_id AS INTEGER)=?'); params.append(int(document_id))
        if unit_type:
            filters.append('f.unit_type=?'); params.append(unit_type)
        if refs:
            for field, value in refs.items():
                filters.append(f"lower(replace(f.{field},'Điều ',''))=lower(?)")
                params.append(value)
        if topic_id:
            review_clause = " AND ut.review_status='verified'" if not include_suggested else " AND ut.review_status!='rejected'"
            filters.append("EXISTS (SELECT 1 FROM unit_topics ut WHERE ut.legal_unit_id=u.id AND ut.topic_id=?" + review_clause + ")")
            params.append(int(topic_id))
        if legal_role:
            filters.append('u.legal_role=?'); params.append(legal_role)
        where_extra = (' AND ' + ' AND '.join(filters)) if filters else ''

        rows = []
        if self.fts5_available:
            try:
                match_clause = 'legal_search_fts MATCH ? AND ' if expression else ''
                query_params = ([expression] if expression else []) + params
                excerpt_expr = "snippet(legal_search_fts,11,'[',']',' … ',22)" if expression else "substr(f.content,1,320)"
                rank_expr = "bm25(legal_search_fts)" if expression else "0"
                sql = f"""SELECT f.entity_type, CAST(f.entity_id AS INTEGER) AS entity_id,
                    f.document_id, d.title, d.document_number, d.pdf_path,
                    d.issue_date, d.effective_date, d.legal_status, d.status_source, d.status_checked_at,
                    f.unit_type, f.heading, f.chapter, f.article, f.clause, f.point,
                    f.content,
                    CASE WHEN f.entity_type='unit' THEN u.start_page ELSE CAST(substr(f.heading,7) AS INTEGER) END AS page_number,
                    CASE WHEN f.entity_type='unit' THEN u.end_page ELSE CAST(substr(f.heading,7) AS INTEGER) END AS end_page,
                    CASE WHEN f.entity_type='unit' THEN u.legal_role ELSE '' END AS legal_role,
                    CASE WHEN f.entity_type='unit' THEN u.source_method ELSE p.source_method END AS source_method,
                    CASE WHEN f.entity_type='unit' THEN u.verification_status ELSE p.verification_status END AS verification_status,
                    {excerpt_expr} AS excerpt,
                    {rank_expr} AS rank
                    FROM legal_search_fts f JOIN documents d ON d.id=f.document_id
                    LEFT JOIN legal_units u ON f.entity_type='unit' AND u.id=CAST(f.entity_id AS INTEGER)
                    LEFT JOIN pages p ON f.entity_type='page' AND p.id=CAST(f.entity_id AS INTEGER)
                    WHERE {match_clause}f.entity_type='unit'{where_extra}
                    ORDER BY rank ASC, f.document_id DESC, page_number ASC LIMIT ?"""
                rows = self._run_search_sql(sql, query_params + [limit])
                # Page-level fallback helps find text that the structural parser did not capture.
                if not rows and not topic_id and not unit_type and not legal_role and not refs:
                    page_params = ([expression] if expression else [])
                    page_filter = ' AND CAST(f.document_id AS INTEGER)=?' if document_id else ''
                    if document_id: page_params.append(int(document_id))
                    page_excerpt_expr = "snippet(legal_search_fts,11,'[',']',' … ',24)" if expression else "substr(f.content,1,320)"
                    page_rank_expr = "bm25(legal_search_fts)" if expression else "0"
                    sql_pages = f"""SELECT f.entity_type, CAST(f.entity_id AS INTEGER) AS entity_id,
                        f.document_id,d.title,d.document_number,d.pdf_path,f.unit_type,
                        d.issue_date,d.effective_date,d.legal_status,d.status_source,d.status_checked_at,
                        f.heading,f.chapter,f.article,f.clause,f.point,f.content,
                        CAST(substr(f.heading,7) AS INTEGER) AS page_number,
                        CAST(substr(f.heading,7) AS INTEGER) AS end_page,'' AS legal_role,
                        p.source_method,p.verification_status,
                        {page_excerpt_expr} AS excerpt,
                        {page_rank_expr} AS rank
                        FROM legal_search_fts f JOIN documents d ON d.id=f.document_id
                        JOIN pages p ON f.entity_type='page' AND p.id=CAST(f.entity_id AS INTEGER)
                        WHERE {match_clause}f.entity_type='page'{page_filter}
                        ORDER BY rank ASC LIMIT ?"""
                    rows = self._run_search_sql(sql_pages, page_params + [limit])
            except sqlite3.OperationalError:
                rows = self._search_like_fallback(text_query, refs, document_id, topic_id,
                                                  unit_type, legal_role, include_suggested, limit, match_mode)
        else:
            rows = self._search_like_fallback(text_query, refs, document_id, topic_id,
                                              unit_type, legal_role, include_suggested, limit, match_mode)
        return [dict(row) for row in rows]

    def _run_search_sql(self, sql, params):
        with self.session() as con:
            return con.execute(sql, params).fetchall()

    def _search_like_fallback(self, text_query, refs, document_id, topic_id,
                              unit_type, legal_role, include_suggested, limit, match_mode='all'):
        """Unicode-aware fallback for SQLite builds without FTS5."""
        import re
        tokens = re.findall(r"[\w]+", self._normalize_search_text(text_query), flags=re.UNICODE)
        filters = []
        params = []
        for field, value in refs.items():
            filters.append(f"lower(replace(u.{field},'Điều ',''))=lower(?)")
            params.append(value)
        if document_id:
            filters.append('u.document_id=?'); params.append(int(document_id))
        if unit_type:
            filters.append('u.unit_type=?'); params.append(unit_type)
        if legal_role:
            filters.append('u.legal_role=?'); params.append(legal_role)
        if topic_id:
            review = "!='rejected'" if include_suggested else "='verified'"
            filters.append(f"EXISTS(SELECT 1 FROM unit_topics ut WHERE ut.legal_unit_id=u.id AND ut.topic_id=? AND ut.review_status {review})")
            params.append(int(topic_id))
        where = ' AND '.join(filters) or '1=1'
        sql = f"""SELECT u.id AS entity_id,u.document_id,d.title,d.document_number,d.pdf_path,
            d.issue_date,d.effective_date,d.legal_status,d.status_source,d.status_checked_at,
            u.unit_type,u.heading,u.chapter,u.article,u.clause,u.point,u.content,
            u.start_page AS page_number,u.end_page,u.legal_role,u.source_method,u.verification_status
            FROM legal_units u JOIN documents d ON d.id=u.document_id
            WHERE {where} ORDER BY d.id DESC,u.start_page"""
        candidates = self._run_search_sql(sql, params)
        matched = []
        phrase = ' '.join(tokens)
        for row in candidates:
            haystack = self._normalize_search_text(' '.join(str(row[key] or '') for key in
                ('title','document_number','heading','chapter','article','clause','point','content')))
            if tokens:
                if match_mode == 'phrase':
                    if phrase not in haystack: continue
                    score = 100 + len(tokens)
                elif match_mode == 'any':
                    count = sum(token in haystack for token in tokens)
                    if count == 0: continue
                    score = count
                else:
                    if not all(token in haystack for token in tokens): continue
                    score = len(tokens)
            else:
                score = 0
            item = dict(row)
            item.update({'entity_type':'unit','excerpt':str(row['content'] or '')[:320],'rank':-score})
            matched.append(item)
        matched.sort(key=lambda item: (item['rank'], item['document_id'], item['page_number']))
        if matched:
            return matched[:limit]

        # Page fallback mirrors FTS behavior when parsing did not produce a matching unit.
        if topic_id or unit_type or legal_role or refs:
            return []
        page_filters = []
        page_params = []
        if document_id:
            page_filters.append('p.document_id=?'); page_params.append(int(document_id))
        page_where = (' WHERE ' + ' AND '.join(page_filters)) if page_filters else ''
        page_sql = f"""SELECT p.id AS entity_id,p.document_id,d.title,d.document_number,d.pdf_path,
            'page' AS unit_type,'Trang '||p.page_number AS heading,'' AS chapter,'' AS article,
            '' AS clause,'' AS point,p.content,p.page_number,p.page_number AS end_page,'' AS legal_role,
            d.issue_date,d.effective_date,d.legal_status,d.status_source,d.status_checked_at,
            p.source_method,p.verification_status
            FROM pages p JOIN documents d ON d.id=p.document_id{page_where} ORDER BY d.id DESC,p.page_number"""
        page_candidates = self._run_search_sql(page_sql, page_params)
        page_matches = []
        for row in page_candidates:
            haystack = self._normalize_search_text(' '.join(str(row[key] or '') for key in
                ('title','document_number','heading','content')))
            if tokens:
                if match_mode == 'phrase':
                    if phrase not in haystack: continue
                    score = 100 + len(tokens)
                elif match_mode == 'any':
                    score = sum(token in haystack for token in tokens)
                    if score == 0: continue
                else:
                    if not all(token in haystack for token in tokens): continue
                    score = len(tokens)
            else:
                score = 0
            item = dict(row)
            item.update({'entity_type':'page','excerpt':str(row['content'] or '')[:320],'rank':-score})
            page_matches.append(item)
        page_matches.sort(key=lambda item: (item['rank'], item['document_id'], item['page_number']))
        return page_matches[:limit]

    def add_document(self, meta, path, pages):
        """Insert a text-layer PDF and its extracted page text."""
        with self.session() as con:
            cur = con.execute("""INSERT INTO documents(title,document_number,issuing_body,issue_date,
                effective_date,pdf_path,text_extraction_method,ocr_page_count,ocr_avg_confidence,ocr_review_status)
                VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (meta["title"],meta.get("number",""),meta.get("body",""),meta.get("issue_date",""),
                 meta.get("effective_date",""),str(path),"text_layer",0,None,"not_required"))
            did = cur.lastrowid
            con.executemany("""INSERT INTO pages(document_id,page_number,content,source_method,ocr_engine,
                ocr_confidence,verification_status) VALUES(?,?,?,?,?,?,?)""",
                [(did, i + 1, page_text, "text_layer", "", None, "not_required")
                 for i, page_text in enumerate(pages)])
            if getattr(self, 'fts5_available', False): self._refresh_search_index(con)
            return did

    def documents(self):
        with self.session() as con:
            return con.execute("""SELECT d.*,(SELECT COUNT(*) FROM pages p WHERE p.document_id=d.id) page_count
                FROM documents d ORDER BY d.id DESC""").fetchall()


    def document_units(self, document_id):
        """Return parsed legal units in source order for the structure explorer."""
        with self.session() as con:
            return con.execute("""SELECT u.*, d.title, d.document_number, d.pdf_path
                FROM legal_units u JOIN documents d ON d.id=u.document_id
                WHERE u.document_id=?
                ORDER BY u.id""", (document_id,)).fetchall()

    def get_unit(self, unit_id):
        with self.session() as con:
            return con.execute("""SELECT u.*, d.title, d.document_number, d.pdf_path
                FROM legal_units u JOIN documents d ON d.id=u.document_id
                WHERE u.id=?""", (unit_id,)).fetchone()

    def delete_document(self, did):
        with self.session() as con:
            con.execute("""DELETE FROM unit_topics WHERE legal_unit_id IN (
                SELECT id FROM legal_units WHERE document_id=?
            )""", (did,))
            cur = con.execute("DELETE FROM documents WHERE id=?", (did,))
            if getattr(self, 'fts5_available', False): self._refresh_search_index(con)
            return cur.rowcount

    def counts(self):
        with self.session() as con:
            return {
                "documents": con.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
                "pages": con.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
                "units": con.execute("SELECT COUNT(*) FROM legal_units").fetchone()[0],
                "topics": con.execute("SELECT COUNT(*) FROM topics").fetchone()[0]
            }

    def add_search_history(self, query, match_mode="all"):
        query = str(query or "").strip()
        if not query:
            return 0
        if match_mode not in ("all", "any", "phrase"):
            raise ValueError("Chế độ khớp tìm kiếm không hợp lệ")
        with self.session() as con:
            con.execute("DELETE FROM search_history WHERE lower(query)=lower(?)",
                        (query,))
            con.execute("INSERT INTO search_history(query,match_mode) VALUES(?,?)",
                        (query, match_mode))
            con.execute("""DELETE FROM search_history WHERE id NOT IN (
                SELECT id FROM search_history ORDER BY searched_at DESC,id DESC LIMIT 20
            )""")
            return 1

    def recent_searches(self, limit=10):
        with self.session() as con:
            return con.execute("""SELECT id,query,match_mode,searched_at
                FROM search_history ORDER BY searched_at DESC,id DESC LIMIT ?""",
                (int(limit),)).fetchall()

    def clear_search_history(self):
        with self.session() as con:
            return con.execute("DELETE FROM search_history").rowcount

    def save_search_result(self, row, citation, note=""):
        if not row:
            raise ValueError("Không có kết quả để lưu.")
        document_id = int(row["document_id"])
        unit_id = int(row["entity_id"]) if row.get("entity_type") == "unit" else None
        page_number = int(row.get("page_number") or 1)
        excerpt = str(row.get("excerpt") or row.get("content") or "").strip()
        with self.session() as con:
            cur = con.execute("""INSERT OR IGNORE INTO saved_search_results(
                document_id,unit_id,page_number,citation,excerpt,note
                ) VALUES(?,?,?,?,?,?)""",
                (document_id, unit_id, page_number, citation, excerpt[:1000], note.strip()))
            return cur.rowcount

    def saved_search_results(self):
        with self.session() as con:
            return con.execute("""SELECT s.*,d.title,d.document_number,d.pdf_path,
                u.article,u.clause,u.point,u.content
                FROM saved_search_results s JOIN documents d ON d.id=s.document_id
                LEFT JOIN legal_units u ON u.id=s.unit_id
                ORDER BY s.created_at DESC,s.id DESC""").fetchall()

    def remove_saved_search_result(self, saved_id):
        with self.session() as con:
            return con.execute("DELETE FROM saved_search_results WHERE id=?",
                               (int(saved_id),)).rowcount

    def topics(self):
        with self.session() as con:
            return con.execute("""SELECT t.*, COUNT(DISTINCT ut.legal_unit_id) AS unit_count
                FROM topics t LEFT JOIN unit_topics ut ON ut.topic_id=t.id
                GROUP BY t.id ORDER BY t.name""").fetchall()

    def topic_units(self, topic_id):
        with self.session() as con:
            return con.execute("""SELECT u.*,d.title,d.document_number,d.pdf_path
                FROM legal_units u JOIN unit_topics ut ON ut.legal_unit_id=u.id
                JOIN documents d ON d.id=u.document_id
                WHERE ut.topic_id=? AND ut.review_status!='rejected' ORDER BY d.id DESC,u.id""", (topic_id,)).fetchall()

    def search(self, query):
        q = f"%{query}%"
        with self.session() as con:
            return con.execute("""SELECT d.title,d.document_number,d.pdf_path,p.page_number,p.content
                FROM pages p JOIN documents d ON d.id=p.document_id
                WHERE p.content LIKE ? OR d.title LIKE ? OR d.document_number LIKE ?
                ORDER BY d.id DESC LIMIT 150""", (q,q,q)).fetchall()

    def insert_units(self, did, units):
        inserted = 0
        with self.session() as con:
            page_methods = {row["page_number"]: (row["source_method"], row["verification_status"])
                            for row in con.execute(
                "SELECT page_number,source_method,verification_status FROM pages WHERE document_id=?", (did,)).fetchall()}
            for u in units:
                start_page = int(u.get("page", 1) or 1)
                end_page = int(u.get("end_page", start_page) or start_page)
                page_sources = [page_methods.get(number, ("text_layer", "not_required"))
                                for number in range(start_page, end_page + 1)]
                ocr_pages = [item for item in page_sources if item[0] == "ocr"]
                is_ocr = bool(ocr_pages)
                source_method = "ocr" if is_ocr else "text_layer"
                verification_status = ("verified" if is_ocr and all(item[1] == "verified" for item in ocr_pages)
                                       else "pending_review" if is_ocr else "not_required")
                cur = con.execute("""INSERT INTO legal_units(
                    document_id,chapter,article,clause,point,heading,content,start_page,end_page,unit_type,
                    footnote_refs,amendment_notes,amendment_status,legal_role,legal_role_source,classification_context,classification_context_text,
                    source_method,verification_status
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (did,u["chapter"],u["article"],u["clause"],u["point"],u["heading"],
                     u["content"],start_page,end_page,u.get("unit_type","article"),
                     json.dumps(u.get("footnote_refs",[]),ensure_ascii=False),
                     json.dumps(u.get("amendment_notes",[]),ensure_ascii=False),
                     u.get("amendment_status","none"),u.get("legal_role","General rule / review"),u.get("legal_role_source","unclassified"),u.get("classification_context","direct"),u.get("classification_context_text",""),
                     source_method,verification_status))
                uid = cur.lastrowid
                inserted += 1
                for topic_id in u.get("topics",[]):
                    con.execute("INSERT OR IGNORE INTO unit_topics(legal_unit_id,topic_id,source,review_status) VALUES(?,?,'automatic','suggested')",
                                (uid,topic_id))
                for note in u.get("amendment_notes", []):
                    if isinstance(note, dict):
                        ref, note_text = str(note.get("reference", "")), str(note.get("text", ""))
                    else:
                        ref, note_text = "", str(note)
                    if note_text.strip():
                        con.execute("INSERT OR IGNORE INTO amendment_reviews(document_id,legal_unit_id,footnote_reference,note_text) VALUES(?,?,?,?)", (did,uid,ref,note_text.strip()))
            if getattr(self, 'fts5_available', False): self._refresh_search_index(con)
        return inserted


    def topic_review_items(self, status="pending"):
        mapping = {"pending": "suggested", "suggested": "suggested", "verified": "verified", "rejected": "rejected", "all": "all"}
        if status not in mapping: raise ValueError("Trạng thái rà soát không hợp lệ")
        with self.session() as con:
            sql = """SELECT ut.legal_unit_id AS unit_id,ut.topic_id,ut.source,ut.review_status AS status,
                ut.reviewer_note,ut.reviewed_at,u.article,u.clause,u.point,u.content,u.start_page,
                d.title,d.document_number,t.name AS topic_name
                FROM unit_topics ut JOIN legal_units u ON u.id=ut.legal_unit_id
                JOIN documents d ON d.id=u.document_id JOIN topics t ON t.id=ut.topic_id"""
            if mapping[status] != "all": sql += " WHERE ut.review_status=?"
            sql += " ORDER BY ut.review_status,d.id DESC,u.id"
            return con.execute(sql, () if mapping[status] == "all" else (mapping[status],)).fetchall()

    def set_topic_review(self, unit_id, topic_id, status, reviewer_note=""):
        if status not in ("verified", "rejected", "suggested"): raise ValueError("Trạng thái liên kết không hợp lệ")
        with self.session() as con:
            cur = con.execute("UPDATE unit_topics SET review_status=?,reviewer_note=?,reviewed_at=CURRENT_TIMESTAMP WHERE legal_unit_id=? AND topic_id=?", (status, reviewer_note.strip(), unit_id, topic_id))
            return cur.rowcount

    def add_verified_topic_link(self, unit_id, topic_id, reviewer_note=""):
        with self.session() as con:
            con.execute("INSERT INTO unit_topics(legal_unit_id,topic_id,source,review_status,reviewer_note,reviewed_at) VALUES(?,?,'manual','verified',?,CURRENT_TIMESTAMP) ON CONFLICT(legal_unit_id,topic_id) DO UPDATE SET source='manual',review_status='verified',reviewer_note=excluded.reviewer_note,reviewed_at=CURRENT_TIMESTAMP", (unit_id, topic_id, reviewer_note.strip()))

    def amendment_review_items(self, status="pending"):
        if status not in ("pending", "verified", "rejected", "all"): raise ValueError("Trạng thái rà soát không hợp lệ")
        with self.session() as con:
            sql = """SELECT a.*,u.article,u.clause,u.point,u.start_page,d.title,d.document_number
                FROM amendment_reviews a LEFT JOIN legal_units u ON u.id=a.legal_unit_id
                JOIN documents d ON d.id=a.document_id"""
            if status != "all": sql += " WHERE a.status=?"
            sql += " ORDER BY a.status,d.id DESC,a.id"
            return con.execute(sql, () if status == "all" else (status,)).fetchall()

    def suggest_provision_amendments(self, document_id):
        from core.amendment_linker import extract_amendment_targets, extract_document_numbers

        with self.session() as con:
            source = con.execute("""SELECT d.id,d.document_number,d.title,p.content AS first_page
                FROM documents d LEFT JOIN pages p ON p.document_id=d.id AND p.page_number=1
                WHERE d.id=?""", (document_id,)).fetchone()
            if not source:
                raise ValueError("Không tìm thấy văn bản sửa đổi vừa nhập.")
            source_numbers = extract_document_numbers(
                " ".join((source["document_number"] or "", source["title"] or ""))
            )
            if not source_numbers:
                source_numbers = extract_document_numbers(source["first_page"] or "")[:1]
            target_numbers = set(extract_document_numbers(source["first_page"] or "")) - set(source_numbers)
            if not target_numbers:
                return 0

            target_documents = []
            candidates = con.execute("""SELECT d.id,d.document_number,d.title,p.content AS first_page
                FROM documents d LEFT JOIN pages p ON p.document_id=d.id AND p.page_number=1
                WHERE d.id!=?""", (document_id,)).fetchall()
            for candidate in candidates:
                identifiers = extract_document_numbers(
                    " ".join((candidate["document_number"] or "", candidate["title"] or "", candidate["first_page"] or ""))
                )
                if target_numbers.intersection(identifiers):
                    target_documents.append(candidate["id"])
            if not target_documents:
                return 0

            source_units = con.execute("""SELECT id,article,unit_type,content FROM legal_units
                WHERE document_id=? AND unit_type IN ('article','clause','point') ORDER BY id""", (document_id,)).fetchall()
            inserted = 0
            article_targets = {}
            for source_unit in source_units:
                default_article = article_targets.get(source_unit["article"], "")
                references = extract_amendment_targets(dict(source_unit), default_article=default_article)
                if not references:
                    continue
                if source_unit["unit_type"] == "article":
                    article_targets[source_unit["article"]] = references[0]["article"]
                for reference in references:
                    conditions = ["document_id IN ({})".format(",".join("?" for _ in target_documents)),
                                  "article=?", "unit_type=?"]
                    params = list(target_documents) + [reference["article"], reference["unit_type"]]
                    if reference["clause"]:
                        conditions.append("clause=?")
                        params.append(reference["clause"])
                    if reference["point"]:
                        conditions.append("point=?")
                        params.append(reference["point"])
                    targets = con.execute(
                        "SELECT id FROM legal_units WHERE " + " AND ".join(conditions) + " ORDER BY document_id,id",
                        params,
                    ).fetchall()
                    for target in targets:
                        cur = con.execute("""INSERT OR IGNORE INTO provision_amendments(
                            source_unit_id,target_unit_id,action,evidence
                        ) VALUES(?,?,?,?)""",
                            (source_unit["id"], target["id"], reference["action"], reference["evidence"]))
                        inserted += cur.rowcount
            return inserted

    def provision_amendment_items(self, status="all"):
        if status not in ("pending", "verified", "rejected", "all"):
            raise ValueError("Trạng thái liên kết sửa đổi không hợp lệ")
        with self.session() as con:
            sql = """SELECT a.*,
                su.article AS source_article,su.start_page AS source_page,
                sd.id AS source_document_id,sd.title AS source_title,
                sd.document_number AS source_document_number,sd.pdf_path AS source_pdf_path,
                tu.article AS target_article,tu.clause AS target_clause,tu.point AS target_point,
                tu.unit_type AS target_unit_type,tu.start_page AS target_page,tu.content AS target_content,
                td.id AS target_document_id,td.title AS target_title,
                td.document_number AS target_document_number,td.pdf_path AS target_pdf_path
                FROM provision_amendments a
                JOIN legal_units su ON su.id=a.source_unit_id
                JOIN documents sd ON sd.id=su.document_id
                JOIN legal_units tu ON tu.id=a.target_unit_id
                JOIN documents td ON td.id=tu.document_id"""
            if status != "all":
                sql += " WHERE a.status=?"
            sql += " ORDER BY a.status,sd.id DESC,su.id,td.id,tu.id"
            return con.execute(sql, () if status == "all" else (status,)).fetchall()

    def detect_document_updates(self, document_id):
        """Summarize amendment links detected for a source document."""
        source = None
        with self.session() as con:
            source = con.execute(
                "SELECT id,title,document_number,effective_date FROM documents WHERE id=?",
                (document_id,),
            ).fetchone()
        if not source:
            raise ValueError("Không tìm thấy văn bản cần kiểm tra cập nhật.")
        items = self.provision_amendment_items("all")
        related = [dict(item) for item in items if item["source_document_id"] == document_id]
        targets = {}
        for item in related:
            target_id = item["target_document_id"]
            entry = targets.setdefault(target_id, {
                "target_document_id": target_id,
                "target_title": item["target_title"],
                "target_document_number": item["target_document_number"],
                "pending": 0,
                "verified": 0,
                "rejected": 0,
                "actions": set(),
                "evidence": [],
            })
            entry[item["status"]] += 1
            entry["actions"].add(item["action"])
            if item["evidence"] not in entry["evidence"]:
                entry["evidence"].append(item["evidence"])
        result = []
        for entry in targets.values():
            entry["actions"] = sorted(entry["actions"])
            result.append(entry)
        return {
            "source": dict(source),
            "target_count": len(result),
            "link_count": len(related),
            "targets": sorted(result, key=lambda item: item["target_document_number"]),
        }

    def document_update_history(self, document_id=None):
        """Return amendment history grouped by source document."""
        items = self.provision_amendment_items("all")
        if document_id is not None:
            items = [item for item in items if item["source_document_id"] == document_id]
        history = {}
        for item in items:
            source_id = item["source_document_id"]
            entry = history.setdefault(source_id, {
                "source_document_id": source_id,
                "source_title": item["source_title"],
                "source_document_number": item["source_document_number"],
                "pending": 0,
                "verified": 0,
                "rejected": 0,
                "targets": set(),
            })
            entry[item["status"]] += 1
            entry["targets"].add(item["target_document_number"])
        result = []
        for entry in history.values():
            entry["targets"] = sorted(target for target in entry["targets"] if target)
            result.append(entry)
        return sorted(result, key=lambda item: item["source_document_id"], reverse=True)

    def provision_amendment_details(self, amendment_id):
        item = next((row for row in self.provision_amendment_items("all") if row["id"] == amendment_id), None)
        if not item:
            return None
        with self.session() as con:
            rows = con.execute("""SELECT unit_type,clause,point,content FROM legal_units
                WHERE document_id=? AND article=? ORDER BY id""",
                (item["source_document_id"], item["source_article"])).fetchall()
        source_text = "\n".join(
            (f"Khoản {row['clause']}" if row["unit_type"] == "clause" else
             f"Điểm {row['point']}" if row["unit_type"] == "point" else "")
            + (f": {row['content']}" if row["unit_type"] != "article" else row["content"])
            for row in rows
        )
        return {**dict(item), "source_content": source_text}

    def set_provision_amendment(self, amendment_id, status, source_reference="", effective_date="", reviewer_note=""):
        import datetime
        if status not in ("pending", "verified", "rejected"):
            raise ValueError("Trạng thái liên kết sửa đổi không hợp lệ")
        if status == "verified":
            if not source_reference.strip():
                raise ValueError("Cần ghi rõ văn bản nguồn khi xác nhận liên kết sửa đổi.")
            if not effective_date:
                raise ValueError("Cần nhập ngày có hiệu lực trước khi xác nhận liên kết sửa đổi.")
        if effective_date:
            try:
                datetime.date.fromisoformat(effective_date)
            except ValueError:
                raise ValueError("Ngày có hiệu lực phải theo định dạng YYYY-MM-DD")
        with self.session() as con:
            cur = con.execute("""UPDATE provision_amendments
                SET status=?,source_reference=?,effective_date=?,reviewer_note=?,reviewed_at=CURRENT_TIMESTAMP
                WHERE id=?""",
                (status, source_reference.strip(), effective_date, reviewer_note.strip(), amendment_id))
            amendment = con.execute("""SELECT a.action,a.target_unit_id,tu.document_id
                FROM provision_amendments a
                JOIN legal_units tu ON tu.id=a.target_unit_id
                WHERE a.id=?""", (amendment_id,)).fetchone()
            if amendment:
                if status == "verified":
                    unit_status_map = {
                        "amends": "amended",
                        "replaces": "replaced",
                        "supplements": "supplemented",
                        "repeals": "repealed",
                    }
                    con.execute("UPDATE legal_units SET amendment_status=? WHERE id=?",
                                (unit_status_map.get(amendment["action"], "amended"), amendment["target_unit_id"]))
                    target_status = "replaced" if amendment["action"] == "replaces" else "partially_amended"
                    con.execute("""UPDATE documents
                        SET legal_status=?,status_source=?,status_checked_at=?
                        WHERE id=?""",
                        (target_status, source_reference.strip(),
                         datetime.date.today().isoformat(), amendment["document_id"]))
                else:
                    other_verified = con.execute(
                        "SELECT 1 FROM provision_amendments WHERE target_unit_id=? AND status='verified' LIMIT 1",
                        (amendment["target_unit_id"],),
                    ).fetchone()
                    if not other_verified:
                        con.execute("UPDATE legal_units SET amendment_status='none' WHERE id=?",
                                    (amendment["target_unit_id"],))
            return cur.rowcount

    def unit_amendments(self, unit_id, verified_only=False):
        """Return amendment records targeting a specific legal unit."""
        with self.session() as con:
            sql = """SELECT a.id,a.action,a.status,a.evidence,a.source_reference,a.effective_date,
                su.article AS source_article,su.clause AS source_clause,su.point AS source_point,
                su.content AS source_content,su.start_page AS source_page,
                sd.id AS source_document_id,sd.title AS source_title,sd.document_number AS source_document_number
                FROM provision_amendments a
                JOIN legal_units su ON su.id=a.source_unit_id
                JOIN documents sd ON sd.id=su.document_id
                WHERE a.target_unit_id=?"""
            if verified_only:
                sql += " AND a.status='verified'"
            sql += " ORDER BY CASE WHEN a.status='verified' THEN 0 ELSE 1 END, a.id DESC"
            return con.execute(sql, (unit_id,)).fetchall()

    def set_amendment_review(self, review_id, status, source_reference="", effective_date="", reviewer_note=""):
        import datetime
        if status not in ("pending", "verified", "rejected"): raise ValueError("Trạng thái ghi chú không hợp lệ")
        if status == "verified" and not source_reference.strip(): raise ValueError("Cần ghi rõ văn bản hoặc nguồn đối chiếu trước khi xác minh.")
        if effective_date:
            try: datetime.date.fromisoformat(effective_date)
            except ValueError: raise ValueError("Ngày có hiệu lực phải theo định dạng YYYY-MM-DD")
        with self.session() as con:
            cur = con.execute("UPDATE amendment_reviews SET status=?,source_reference=?,effective_date=?,reviewer_note=?,reviewed_at=CURRENT_TIMESTAMP WHERE id=?", (status,source_reference.strip(),effective_date,reviewer_note.strip(),review_id))
            return cur.rowcount

    def insert_unlinked_amendment_notes(self, document_id, notes):
        count = 0
        with self.session() as con:
            for note in notes:
                cur = con.execute("INSERT OR IGNORE INTO amendment_reviews(document_id,legal_unit_id,footnote_reference,note_text) VALUES(?,NULL,?,?)", (document_id,str(note.get("reference", "")),str(note.get("text", "")).strip()))
                count += cur.rowcount
        return count

    def document_review_items(self):
        with self.session() as con:
            return con.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()

    def set_document_legal_status(self, document_id, status, source, checked_at=""):
        import datetime
        if status not in ("unknown", "in_force", "expired", "replaced", "partially_amended"): raise ValueError("Tình trạng văn bản không hợp lệ")
        if status != "unknown" and not source.strip(): raise ValueError("Cần ghi rõ nguồn xác minh tình trạng văn bản.")
        if checked_at:
            try: datetime.date.fromisoformat(checked_at)
            except ValueError: raise ValueError("Ngày kiểm tra phải theo định dạng YYYY-MM-DD")
        with self.session() as con:
            return con.execute("UPDATE documents SET legal_status=?,status_source=?,status_checked_at=? WHERE id=?", (status,source.strip(),checked_at,document_id)).rowcount

    def set_legal_summary(self, unit_id, summary, status="draft",
                          source_reference="", reviewer_name="", reviewer_note=""):
        if status not in ("draft", "verified", "rejected"):
            raise ValueError("Trạng thái tóm tắt không hợp lệ")
        summary = summary.strip()
        if not summary:
            raise ValueError("Nội dung tóm tắt không được để trống.")
        if status == "verified":
            if not source_reference.strip():
                raise ValueError("Cần ghi rõ nguồn pháp lý trước khi xác minh tóm tắt.")
            if not reviewer_name.strip():
                raise ValueError("Cần ghi người hoặc đơn vị đã rà soát tóm tắt.")
        with self.session() as con:
            return con.execute("""INSERT INTO legal_summaries(
                legal_unit_id,summary,status,source_reference,reviewer_name,reviewer_note,reviewed_at
                ) VALUES(?,?,?,?,?,?,CASE WHEN ?='draft' THEN NULL ELSE CURRENT_TIMESTAMP END)
                ON CONFLICT(legal_unit_id) DO UPDATE SET
                    summary=excluded.summary,status=excluded.status,
                    source_reference=excluded.source_reference,
                    reviewer_name=excluded.reviewer_name,
                    reviewer_note=excluded.reviewer_note,
                    reviewed_at=CASE WHEN excluded.status='draft' THEN NULL ELSE CURRENT_TIMESTAMP END""",
                (unit_id, summary, status, source_reference.strip(),
                 reviewer_name.strip(), reviewer_note.strip(), status)).rowcount

    def legal_summary(self, unit_id):
        with self.session() as con:
            row = con.execute("""SELECT s.*,u.article,u.clause,u.point,d.title,d.document_number,d.pdf_path,u.start_page
                FROM legal_summaries s JOIN legal_units u ON u.id=s.legal_unit_id
                JOIN documents d ON d.id=u.document_id WHERE s.legal_unit_id=?""",
                (unit_id,)).fetchone()
            return dict(row) if row else None

    def legal_summary_items(self, status="all"):
        if status not in ("all", "draft", "verified", "rejected"):
            raise ValueError("Trạng thái tóm tắt không hợp lệ")
        with self.session() as con:
            sql = """SELECT s.*,u.article,u.clause,u.point,u.content,u.start_page,
                d.title,d.document_number,d.pdf_path
                FROM legal_summaries s JOIN legal_units u ON u.id=s.legal_unit_id
                JOIN documents d ON d.id=u.document_id"""
            params = ()
            if status != "all":
                sql += " WHERE s.status=?"
                params = (status,)
            sql += " ORDER BY s.status,d.id DESC,u.id"
            return con.execute(sql, params).fetchall()

    def legal_units_for_summary(self):
        with self.session() as con:
            return con.execute("""SELECT u.id AS unit_id,u.article,u.clause,u.point,u.content,u.start_page,
                d.title,d.document_number,d.pdf_path,
                s.summary,s.status,s.source_reference,s.reviewer_name,s.reviewer_note,s.reviewed_at
                FROM legal_units u JOIN documents d ON d.id=u.document_id
                LEFT JOIN legal_summaries s ON s.legal_unit_id=u.id
                WHERE u.content IS NOT NULL AND trim(u.content)!=''
                ORDER BY d.id DESC,u.id""").fetchall()

    def get_page_text(self, doc_id, page_number):
        with self.session() as con:
            return con.execute("SELECT * FROM pages WHERE document_id=? AND page_number=?",
                               (doc_id,page_number)).fetchone()

    def document_pages_with_metadata(self, document_id):
        with self.session() as con:
            return con.execute("SELECT * FROM pages WHERE document_id=? ORDER BY page_number",
                               (document_id,)).fetchall()
    def find_document_by_path(self, path):
        """Find an imported document by its normalized source path."""
        from pathlib import Path
        target = str(Path(path).expanduser().resolve())
        with self.session() as con:
            rows = con.execute("SELECT * FROM documents ORDER BY id DESC").fetchall()
            for row in rows:
                try:
                    stored = str(Path(row["pdf_path"]).expanduser().resolve())
                except (OSError, TypeError, ValueError):
                    stored = str(row["pdf_path"])
                if stored == target:
                    return row
        return None

    def rebuild_search_index(self):
        """Rebuild the local full-text index without changing legal source records."""
        with self.session() as con:
            if not getattr(self, "fts5_available", False):
                return {"available": False, "units": 0, "pages": 0}
            self._refresh_search_index(con)
            units = con.execute("SELECT COUNT(*) FROM legal_units").fetchone()[0]
            pages = con.execute("SELECT COUNT(*) FROM pages").fetchone()[0]
            con.execute("INSERT INTO search_index_meta(key,value) VALUES('version','2') "
                         "ON CONFLICT(key) DO UPDATE SET value='2'")
            return {"available": True, "units": units, "pages": pages}

    def integrity_report(self):
        """Return non-destructive SQLite and source-file diagnostics."""
        from pathlib import Path
        with self.session() as con:
            integrity_rows = con.execute("PRAGMA integrity_check").fetchall()
            integrity_messages = [str(row[0]) for row in integrity_rows]
            foreign_key_issues = [dict(row) for row in con.execute("PRAGMA foreign_key_check").fetchall()]
            counts = {
                "documents": con.execute("SELECT COUNT(*) FROM documents").fetchone()[0],
                "pages": con.execute("SELECT COUNT(*) FROM pages").fetchone()[0],
                "units": con.execute("SELECT COUNT(*) FROM legal_units").fetchone()[0],
                "topics": con.execute("SELECT COUNT(*) FROM topics").fetchone()[0],
                "topic_links": con.execute("SELECT COUNT(*) FROM unit_topics").fetchone()[0],
                "amendment_notes": con.execute("SELECT COUNT(*) FROM amendment_reviews").fetchone()[0],
            }
            documents = con.execute("SELECT id,title,pdf_path FROM documents ORDER BY id").fetchall()
            missing_sources = []
            for row in documents:
                source = Path(str(row["pdf_path"] or "")).expanduser()
                if not source.is_file():
                    missing_sources.append({"id": row["id"], "title": row["title"], "path": str(source)})
            empty_pages = con.execute("SELECT COUNT(*) FROM pages WHERE trim(content)=''").fetchone()[0]
            fts_count = None
            if getattr(self, "fts5_available", False):
                fts_count = con.execute("SELECT COUNT(*) FROM legal_search_fts").fetchone()[0]
            return {
                "integrity": integrity_messages,
                "foreign_key_issues": foreign_key_issues,
                "counts": counts,
                "missing_sources": missing_sources,
                "empty_pages": empty_pages,
                "fts5_available": bool(getattr(self, "fts5_available", False)),
                "search_index_rows": fts_count,
            }

    def backup_to(self, destination):
        """Create and validate an atomic SQLite backup using the online backup API."""
        import os
        import tempfile
        from pathlib import Path
        destination = Path(destination).expanduser().resolve()
        source = Path(self.path).expanduser().resolve()
        if destination == source:
            raise ValueError("Tệp sao lưu không được trùng với cơ sở dữ liệu đang sử dụng.")
        if destination.exists():
            raise FileExistsError("Tệp đích đã tồn tại. Hãy chọn tên tệp sao lưu mới.")
        destination.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(prefix=f".{destination.name}.", suffix=".tmp", dir=destination.parent)
        os.close(fd)
        temporary = Path(temporary_name)
        source_con = None
        target_con = None
        try:
            source_con = self.connect()
            target_con = sqlite3.connect(str(temporary))
            source_con.backup(target_con)
            target_con.commit()
            target_con.close(); target_con = None
            source_con.close(); source_con = None

            check = sqlite3.connect(str(temporary))
            try:
                result = check.execute("PRAGMA integrity_check").fetchone()
                if not result or result[0] != "ok":
                    raise sqlite3.DatabaseError("Bản sao lưu không vượt qua kiểm tra toàn vẹn.")
            finally:
                check.close()

            # Check again immediately before publishing the validated snapshot.
            if destination.exists():
                raise FileExistsError("Tệp đích vừa được tạo bởi tiến trình khác. Hãy chọn tên mới.")
            os.replace(temporary, destination)
            return destination
        except Exception:
            if target_con is not None:
                target_con.close()
            if source_con is not None:
                source_con.close()
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass
            raise

