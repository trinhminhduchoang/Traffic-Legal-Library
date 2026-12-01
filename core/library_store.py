"""Simple in-memory library store persisted to JSON (no database required)."""
from datetime import datetime
import json
import os
from pathlib import Path
import re
import tempfile

from config import BASE_DIR, DOCS_DIR, LIBRARY_PATH
from core.pdf_processor import (
    extract_document_number,
    extract_effective_date,
    extract_text_file,
    parse_legal_units,
)
from core.simple_query import normalize_text
from core.topic_classifier import classify_units

DEFAULT_TOPICS = (
    ("Alcohol limits", "Quy định về nồng độ cồn đối với người điều khiển phương tiện."),
    ("Driving licences", "Quy định về giấy phép lái xe và điều kiện điều khiển phương tiện."),
    ("Helmet requirements", "Quy định về đội mũ bảo hiểm khi tham gia giao thông."),
    ("Mobile phone use", "Quy định về sử dụng điện thoại và thiết bị điện tử khi điều khiển xe."),
    ("Red-light violations", "Quy định về việc chấp hành tín hiệu đèn giao thông."),
    ("Speed limits", "Quy định về tốc độ và khoảng cách an toàn."),
    ("Stopping and parking", "Quy định về dừng xe và đỗ xe."),
    ("Traffic signals and signs", "Quy định về tín hiệu, biển báo và vạch kẻ đường."),
    ("Wrong-way driving", "Quy định về chiều lưu thông và đường một chiều."),
)

VALID_MATCH_MODES = ("all", "any", "phrase")


def _now_timestamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _tokenize(value):
    return re.findall(r"[\w]+", normalize_text(value), flags=re.UNICODE)


def _extract_reference(query):
    """Extract explicit Vietnamese legal coordinates (Điều/Khoản/Điểm) from a query."""
    remaining = str(query or "")
    refs = {}
    match = re.search(
        r"\bđiều\s*(\d+[a-z]?)(?:\s*\(\s*(\d+)\s*\))?(?:\s*\(\s*([a-zđ])\s*\))?",
        remaining,
        flags=re.IGNORECASE,
    )
    if match:
        refs["article"] = match.group(1)
        if match.group(2):
            refs["clause"] = match.group(2)
        if match.group(3):
            refs["point"] = match.group(3).lower()
        remaining = remaining[: match.start()] + " " + remaining[match.end() :]
    match = re.search(r"\bkhoản\s*(\d+)", remaining, flags=re.IGNORECASE)
    if match:
        refs.setdefault("clause", match.group(1))
        remaining = remaining[: match.start()] + " " + remaining[match.end() :]
    match = re.search(r"\bđiểm\s*([a-zđ])\b", remaining, flags=re.IGNORECASE)
    if match:
        refs.setdefault("point", match.group(1).lower())
        remaining = remaining[: match.start()] + " " + remaining[match.end() :]
    return refs, remaining.strip()


def _make_excerpt(text, tokens, max_len=280):
    raw = str(text or "").strip()
    if len(raw) <= max_len or not tokens:
        return raw[:max_len]
    folded = normalize_text(raw)
    pos = -1
    for token in tokens:
        idx = folded.find(token)
        if idx != -1 and (pos == -1 or idx < pos):
            pos = idx
    if pos == -1:
        return raw[:max_len]
    start = max(0, pos - 60)
    end = min(len(raw), start + max_len)
    snippet = raw[start:end].strip()
    if start > 0:
        snippet = "… " + snippet
    if end < len(raw):
        snippet = snippet + " …"
    return snippet


def _atomic_write_json(target_path, payload):
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, target)
    except Exception:
        tmp_path.unlink(missing_ok=True)
        raise


class LibraryStore:
    """Stores documents, pages, parsed units, topics, and saved results in Python lists + JSON."""

    def __init__(self, path=LIBRARY_PATH, auto_load_docs=False):
        self.path = Path(path)
        self.documents_list = []
        self.pages_list = []
        self.units_list = []
        self.topics_list = []
        self.unit_topics_list = []
        self.search_history_list = []
        self.saved_results_list = []
        self._next_ids = {
            "documents": 1,
            "pages": 1,
            "units": 1,
            "topics": 1,
            "search_history": 1,
            "saved_results": 1,
        }
        self._doc_by_id = {}
        self._unit_by_id = {}
        self._search_cache_units = {}
        self._search_cache_pages = {}

        self._load_or_initialize()
        if auto_load_docs and not self.documents_list:
            self.sync_documents_folder()

    def _next_id(self, name):
        value = int(self._next_ids.get(name, 1))
        self._next_ids[name] = value + 1
        return value

    @staticmethod
    def _normalize_source_path(path):
        try:
            resolved = Path(path).expanduser().resolve()
            try:
                return resolved.relative_to(BASE_DIR.resolve()).as_posix()
            except ValueError:
                return str(resolved)
        except (OSError, TypeError, ValueError):
            return str(path)

    @staticmethod
    def _resolve_source_path(stored_path):
        raw = str(stored_path or "")
        if not raw:
            return Path("")
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            return (BASE_DIR / candidate).resolve()
        try:
            return candidate.resolve()
        except (OSError, TypeError, ValueError):
            return candidate

    def _seed_default_topics(self):
        existing = {topic["name"] for topic in self.topics_list}
        for name, description in DEFAULT_TOPICS:
            if name not in existing:
                self.topics_list.append({
                    "id": self._next_id("topics"),
                    "name": name,
                    "description": description,
                })
        self.topics_list.sort(key=lambda item: item["name"])

    def _rebuild_indexes(self):
        self._doc_by_id = {doc["id"]: doc for doc in self.documents_list}
        self._unit_by_id = {unit["id"]: unit for unit in self.units_list}

        self._search_cache_units = {}
        for unit in self.units_list:
            doc = self._doc_by_id.get(unit["document_id"], {})
            combined = " ".join(
                str(v or "")
                for v in (
                    doc.get("title"),
                    doc.get("document_number"),
                    unit.get("heading"),
                    unit.get("chapter"),
                    unit.get("article"),
                    unit.get("clause"),
                    unit.get("point"),
                    unit.get("content"),
                )
            )
            tokens = _tokenize(combined)
            self._search_cache_units[unit["id"]] = (set(tokens), " " + " ".join(tokens) + " ")

        self._search_cache_pages = {}
        for page in self.pages_list:
            doc = self._doc_by_id.get(page["document_id"], {})
            combined = " ".join(
                str(v or "")
                for v in (doc.get("title"), doc.get("document_number"), f"Trang {page['page_number']}", page.get("content"))
            )
            tokens = _tokenize(combined)
            self._search_cache_pages[page["id"]] = (set(tokens), " " + " ".join(tokens) + " ")

    def _load_or_initialize(self):
        if self.path.is_file():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.documents_list = list(raw.get("documents", []))
            self.pages_list = list(raw.get("pages", []))
            self.units_list = list(raw.get("legal_units", []))
            self.topics_list = list(raw.get("topics", []))
            self.unit_topics_list = list(raw.get("unit_topics", []))
            self.search_history_list = list(raw.get("search_history", []))
            self.saved_results_list = list(raw.get("saved_search_results", []))
            saved_next = raw.get("next_ids", {})
            collections = {
                "documents": self.documents_list,
                "pages": self.pages_list,
                "units": self.units_list,
                "topics": self.topics_list,
                "search_history": self.search_history_list,
                "saved_results": self.saved_results_list,
            }
            for key, items in collections.items():
                max_id = max((int(item.get("id", 0)) for item in items), default=0)
                self._next_ids[key] = max(int(saved_next.get(key, 1)), max_id + 1)
            self._seed_default_topics()
            self._rebuild_indexes()
            return

        self._seed_default_topics()
        self._rebuild_indexes()
        self._save()

    def _save(self):
        payload = {
            "format_version": 2,
            "next_ids": dict(self._next_ids),
            "documents": self.documents_list,
            "pages": self.pages_list,
            "legal_units": self.units_list,
            "topics": self.topics_list,
            "unit_topics": self.unit_topics_list,
            "search_history": self.search_history_list,
            "saved_search_results": self.saved_results_list,
        }
        _atomic_write_json(self.path, payload)

    # ------------------------------------------------------------------
    # Document management
    # ------------------------------------------------------------------

    def add_document(self, meta, path, pages):
        did = self._next_id("documents")
        self.documents_list.append({
            "id": did,
            "title": str(meta["title"]),
            "document_number": str(meta.get("number", "") or ""),
            "effective_date": str(meta.get("effective_date", "") or ""),
            "pdf_path": self._normalize_source_path(path),
            "imported_at": _now_timestamp(),
        })
        for index, page_text in enumerate(pages, start=1):
            self.pages_list.append({
                "id": self._next_id("pages"),
                "document_id": did,
                "page_number": index,
                "content": str(page_text or ""),
            })
        self._rebuild_indexes()
        self._save()
        return did

    def insert_units(self, did, units):
        inserted = 0
        seen_topics = {(item["legal_unit_id"], item["topic_id"]) for item in self.unit_topics_list}
        for unit in units:
            start_page = int(unit.get("page", 1) or 1)
            end_page = int(unit.get("end_page", start_page) or start_page)
            uid = self._next_id("units")
            self.units_list.append({
                "id": uid,
                "document_id": did,
                "chapter": unit.get("chapter", ""),
                "article": unit.get("article", ""),
                "clause": unit.get("clause", ""),
                "point": unit.get("point", ""),
                "heading": unit.get("heading", ""),
                "content": unit.get("content", ""),
                "start_page": start_page,
                "end_page": end_page,
                "unit_type": unit.get("unit_type", "article"),
                "legal_role": unit.get("legal_role", "General rule / review"),
            })
            inserted += 1
            for topic_id in unit.get("topics", []):
                if (uid, topic_id) not in seen_topics:
                    self.unit_topics_list.append({"legal_unit_id": uid, "topic_id": topic_id})
                    seen_topics.add((uid, topic_id))
        self._rebuild_indexes()
        self._save()
        return inserted

    def import_text_file(self, path):
        file_path = Path(path).expanduser().resolve()
        pages = extract_text_file(file_path)
        units, report = parse_legal_units(pages, return_report=True)
        units = classify_units(units, self.topics())
        meta = {
            "title": file_path.stem,
            "number": extract_document_number(pages[0]),
            "effective_date": extract_effective_date("\n".join(pages)),
        }
        did = self.add_document(meta, str(file_path), pages)
        try:
            unit_count = self.insert_units(did, units)
        except Exception:
            self.delete_document(did)
            raise
        return {"document_id": did, "pages": len(pages), "units": unit_count, "report": report}

    def sync_documents_folder(self, folder=DOCS_DIR):
        docs_dir = Path(folder)
        if not docs_dir.is_dir():
            return 0
        imported = 0
        for file_path in sorted(docs_dir.glob("*.txt")):
            if self.find_document_by_path(file_path):
                continue
            self.import_text_file(file_path)
            imported += 1
        return imported

    def documents(self):
        page_counts = {}
        for page in self.pages_list:
            did = page["document_id"]
            page_counts[did] = page_counts.get(did, 0) + 1
        return [
            {**doc, "page_count": page_counts.get(doc["id"], 0)}
            for doc in sorted(self.documents_list, key=lambda item: item["id"], reverse=True)
        ]

    def document_units(self, document_id):
        doc = self._doc_by_id.get(document_id)
        if not doc:
            return []
        units = sorted((u for u in self.units_list if u["document_id"] == document_id), key=lambda item: item["id"])
        return [
            {
                **unit,
                "title": doc["title"],
                "document_number": doc["document_number"],
                "pdf_path": doc["pdf_path"],
            }
            for unit in units
        ]

    def delete_document(self, did):
        if did not in self._doc_by_id:
            return 0
        unit_ids = {u["id"] for u in self.units_list if u["document_id"] == did}
        self.documents_list = [d for d in self.documents_list if d["id"] != did]
        self.pages_list = [p for p in self.pages_list if p["document_id"] != did]
        self.units_list = [u for u in self.units_list if u["document_id"] != did]
        self.unit_topics_list = [ut for ut in self.unit_topics_list if ut["legal_unit_id"] not in unit_ids]
        self.saved_results_list = [
            sr for sr in self.saved_results_list if sr["document_id"] != did and sr.get("unit_id") not in unit_ids
        ]
        self._rebuild_indexes()
        self._save()
        return 1

    def counts(self):
        return {
            "documents": len(self.documents_list),
            "pages": len(self.pages_list),
            "units": len(self.units_list),
            "topics": len(self.topics_list),
        }

    def document_pages_with_metadata(self, document_id):
        pages = [dict(p) for p in self.pages_list if p["document_id"] == document_id]
        pages.sort(key=lambda item: item["page_number"])
        return pages

    def find_document_by_path(self, path):
        target = self._resolve_source_path(path)
        for doc in sorted(self.documents_list, key=lambda item: item["id"], reverse=True):
            if self._resolve_source_path(doc.get("pdf_path")) == target:
                return dict(doc)
        return None

    # ------------------------------------------------------------------
    # Topics, search, history, and saved results
    # ------------------------------------------------------------------

    def topics(self):
        counts = {}
        for link in self.unit_topics_list:
            counts.setdefault(link["topic_id"], set()).add(link["legal_unit_id"])
        return [
            {**topic, "unit_count": len(counts.get(topic["id"], ()))}
            for topic in sorted(self.topics_list, key=lambda item: item["name"])
        ]

    def topic_units(self, topic_id):
        unit_ids = [link["legal_unit_id"] for link in self.unit_topics_list if link["topic_id"] == topic_id]
        rows = []
        for uid in unit_ids:
            unit = self._unit_by_id.get(uid)
            if not unit:
                continue
            doc = self._doc_by_id.get(unit["document_id"], {})
            rows.append({
                **unit,
                "title": doc.get("title", ""),
                "document_number": doc.get("document_number", ""),
                "pdf_path": doc.get("pdf_path", ""),
            })
        rows.sort(key=lambda item: (-item["document_id"], item["id"]))
        return rows

    @staticmethod
    def _matches_query(tokens, phrase_text, query_tokens, match_mode):
        if not query_tokens:
            return True, 0
        if match_mode == "phrase":
            phrase = " " + " ".join(query_tokens) + " "
            return (phrase in phrase_text), 100 + len(query_tokens) * 10
        if match_mode == "any":
            hits = sum(1 for token in query_tokens if token in tokens)
            return (hits > 0), hits * 10
        hits = sum(1 for token in query_tokens if token in tokens)
        if hits != len(query_tokens):
            return False, 0
        score = hits * 15 + (25 if (" " + " ".join(query_tokens) + " ") in phrase_text else 0)
        return True, score

    def search_advanced(
        self,
        query="",
        match_mode="all",
        document_id=None,
        topic_id=None,
        unit_type=None,
        legal_role=None,
        limit=100,
    ):
        query = (query or "").strip()
        if match_mode not in VALID_MATCH_MODES:
            raise ValueError("Chế độ khớp tìm kiếm không hợp lệ")

        refs, text_query = _extract_reference(query)
        query_tokens = _tokenize(text_query)
        if not query_tokens and not refs and not (document_id or topic_id or unit_type or legal_role):
            return []

        allowed_topic_units = None
        if topic_id is not None:
            tid = int(topic_id)
            allowed_topic_units = {
                link["legal_unit_id"] for link in self.unit_topics_list if link["topic_id"] == tid
            }

        unit_matches = []
        for unit in self.units_list:
            if document_id is not None and unit["document_id"] != int(document_id):
                continue
            if unit_type and unit["unit_type"] != unit_type:
                continue
            if legal_role and unit["legal_role"] != legal_role:
                continue
            if allowed_topic_units is not None and unit["id"] not in allowed_topic_units:
                continue
            if refs:
                if "article" in refs:
                    art_num = re.sub(r"^điều\s*", "", unit["article"], flags=re.IGNORECASE).strip().lower()
                    if art_num != refs["article"].lower():
                        continue
                if "clause" in refs and str(unit["clause"]).lower() != refs["clause"].lower():
                    continue
                if "point" in refs and str(unit["point"]).lower() != refs["point"].lower():
                    continue

            tokens, phrase_text = self._search_cache_units.get(unit["id"], (set(), ""))
            matched, score = self._matches_query(tokens, phrase_text, query_tokens, match_mode)
            if not matched:
                continue

            doc = self._doc_by_id.get(unit["document_id"], {})
            unit_matches.append({
                "entity_type": "unit",
                "entity_id": unit["id"],
                "document_id": unit["document_id"],
                "title": doc.get("title", ""),
                "document_number": doc.get("document_number", ""),
                "pdf_path": doc.get("pdf_path", ""),
                "effective_date": doc.get("effective_date", ""),
                "unit_type": unit["unit_type"],
                "heading": unit["heading"],
                "chapter": unit["chapter"],
                "article": unit["article"],
                "clause": unit["clause"],
                "point": unit["point"],
                "content": unit["content"],
                "page_number": unit["start_page"],
                "end_page": unit["end_page"],
                "legal_role": unit["legal_role"],
                "excerpt": _make_excerpt(unit["content"], query_tokens),
                "rank": -score,
            })

        if unit_matches:
            unit_matches.sort(key=lambda item: (item["rank"], -item["document_id"], item["page_number"], item["entity_id"]))
            return unit_matches[:limit]

        if topic_id or unit_type or legal_role or refs:
            return []

        page_matches = []
        for page in self.pages_list:
            if document_id is not None and page["document_id"] != int(document_id):
                continue
            tokens, phrase_text = self._search_cache_pages.get(page["id"], (set(), ""))
            matched, score = self._matches_query(tokens, phrase_text, query_tokens, match_mode)
            if not matched:
                continue

            doc = self._doc_by_id.get(page["document_id"], {})
            page_matches.append({
                "entity_type": "page",
                "entity_id": page["id"],
                "document_id": page["document_id"],
                "title": doc.get("title", ""),
                "document_number": doc.get("document_number", ""),
                "pdf_path": doc.get("pdf_path", ""),
                "effective_date": doc.get("effective_date", ""),
                "unit_type": "page",
                "heading": f"Trang {page['page_number']}",
                "chapter": "",
                "article": "",
                "clause": "",
                "point": "",
                "content": page["content"],
                "page_number": page["page_number"],
                "end_page": page["page_number"],
                "legal_role": "",
                "excerpt": _make_excerpt(page["content"], query_tokens),
                "rank": -score,
            })

        page_matches.sort(key=lambda item: (item["rank"], -item["document_id"], item["page_number"]))
        return page_matches[:limit]

    def add_search_history(self, query, match_mode="all"):
        query = str(query or "").strip()
        if not query:
            return 0
        if match_mode not in VALID_MATCH_MODES:
            raise ValueError("Chế độ khớp tìm kiếm không hợp lệ")
        self.search_history_list = [
            item for item in self.search_history_list if item["query"].lower() != query.lower()
        ]
        self.search_history_list.insert(0, {
            "id": self._next_id("search_history"),
            "query": query,
            "match_mode": match_mode,
            "searched_at": _now_timestamp(),
        })
        self.search_history_list = self.search_history_list[:20]
        self._save()
        return 1

    def recent_searches(self, limit=10):
        return [dict(item) for item in self.search_history_list[: int(limit)]]

    def clear_search_history(self):
        count = len(self.search_history_list)
        self.search_history_list = []
        self._save()
        return count

    def save_search_result(self, row, citation, note=""):
        if not row:
            raise ValueError("Không có kết quả để lưu.")
        document_id = int(row["document_id"])
        unit_id = int(row["entity_id"]) if row.get("entity_type") == "unit" else None
        page_number = int(row.get("page_number") or 1)
        excerpt = str(row.get("excerpt") or row.get("content") or "").strip()[:1000]
        for existing in self.saved_results_list:
            if (
                existing["document_id"] == document_id
                and existing.get("unit_id") == unit_id
                and existing["page_number"] == page_number
                and existing["citation"] == citation
            ):
                return 0
        self.saved_results_list.insert(0, {
            "id": self._next_id("saved_results"),
            "document_id": document_id,
            "unit_id": unit_id,
            "page_number": page_number,
            "citation": citation,
            "excerpt": excerpt,
            "note": note.strip(),
            "created_at": _now_timestamp(),
        })
        self._save()
        return 1

    def saved_search_results(self):
        rows = []
        for item in self.saved_results_list:
            doc = self._doc_by_id.get(item["document_id"], {})
            unit = self._unit_by_id.get(item.get("unit_id")) or {}
            rows.append({
                **item,
                "title": doc.get("title", ""),
                "document_number": doc.get("document_number", ""),
                "pdf_path": doc.get("pdf_path", ""),
                "article": unit.get("article"),
                "clause": unit.get("clause"),
                "point": unit.get("point"),
                "content": unit.get("content"),
            })
        return rows

    def remove_saved_search_result(self, saved_id):
        before = len(self.saved_results_list)
        self.saved_results_list = [item for item in self.saved_results_list if item["id"] != int(saved_id)]
        removed = before - len(self.saved_results_list)
        if removed:
            self._save()
        return removed
