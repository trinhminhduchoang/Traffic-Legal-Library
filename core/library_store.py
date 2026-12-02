"""In-memory library store loaded from a single JSON source (data/library.json)."""
import json
from pathlib import Path
import re

from config import BASE_DIR, LIBRARY_PATH, ensure_directories
from core.algorithms import (
    binary_search_by_id,
    build_inverted_index,
    merge_sort,
    query_inverted_index,
)
from core.simple_query import normalize_text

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


def _tokenize(value):
    """Tokenize normalized text into lowercase alphanumeric words."""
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
    """Build a short preview snippet centered near the first matched token."""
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


class LibraryStore:
    """Read-only repository loading legal documents, units, and topics from JSON."""

    def __init__(self, path=LIBRARY_PATH):
        """Load JSON data into Python lists and build inverted search indexes."""
        ensure_directories()
        self.path = Path(path)
        self.documents_list = []
        self.pages_list = []
        self.units_list = []
        self.topics_list = []
        self.unit_topics_list = []
        self._unit_tokens = {}
        self._page_tokens = {}
        self._unit_inverted_index = {}
        self._page_inverted_index = {}

        self._load_from_json()

    @staticmethod
    def _resolve_source_path(stored_path):
        """Resolve a stored relative or absolute path against BASE_DIR."""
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

    def get_document(self, doc_id):
        """Find one document record in O(log n) using Binary Search."""
        return binary_search_by_id(self.documents_list, doc_id)

    def get_page(self, page_id):
        """Find one page record in O(log n) using Binary Search."""
        return binary_search_by_id(self.pages_list, page_id)

    def get_unit(self, unit_id):
        """Find one legal unit record in O(log n) using Binary Search."""
        return binary_search_by_id(self.units_list, unit_id)

    def _seed_default_topics(self):
        """Ensure the 9 default traffic law topics exist in topics_list."""
        existing = {topic["name"] for topic in self.topics_list}
        next_tid = max((int(t.get("id", 0)) for t in self.topics_list), default=0) + 1
        for name, description in DEFAULT_TOPICS:
            if name not in existing:
                self.topics_list.append({
                    "id": next_tid,
                    "name": name,
                    "description": description,
                })
                next_tid += 1
        self.topics_list = sorted(self.topics_list, key=lambda item: item["id"])

    def _rebuild_indexes(self):
        """Rebuild token caches and Inverted Indexes for fast keyword lookup."""
        self._unit_tokens = {}
        for unit in self.units_list:
            doc = self.get_document(unit["document_id"]) or {}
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
            self._unit_tokens[unit["id"]] = (set(tokens), " " + " ".join(tokens) + " ")

        self._page_tokens = {}
        for page in self.pages_list:
            doc = self.get_document(page["document_id"]) or {}
            combined = " ".join(
                str(v or "")
                for v in (doc.get("title"), doc.get("document_number"), f"Trang {page['page_number']}", page.get("content"))
            )
            tokens = _tokenize(combined)
            self._page_tokens[page["id"]] = (set(tokens), " " + " ".join(tokens) + " ")

        self._unit_inverted_index = build_inverted_index(
            self.units_list, lambda unit: self._unit_tokens[unit["id"]][0]
        )
        self._page_inverted_index = build_inverted_index(
            self.pages_list, lambda page: self._page_tokens[page["id"]][0]
        )

    def _load_from_json(self):
        """Load library data strictly from the JSON file and build search indexes."""
        if self.path.is_file():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self.documents_list = [
                {**doc, "source_path": doc.get("source_path") or doc.get("pdf_path") or ""}
                for doc in raw.get("documents", [])
            ]
            self.pages_list = list(raw.get("pages", []))
            self.units_list = list(raw.get("legal_units", []))
            self.topics_list = list(raw.get("topics", []))
            self.unit_topics_list = list(raw.get("unit_topics", []))
            self._sort_primary_lists()

        self._seed_default_topics()
        self._rebuild_indexes()

    def _sort_primary_lists(self):
        """Ensure ID-indexed lists remain ascending via Merge Sort so Binary Search stays valid."""
        self.documents_list = merge_sort(self.documents_list, key=lambda item: item["id"])
        self.pages_list = merge_sort(self.pages_list, key=lambda item: item["id"])
        self.units_list = merge_sort(self.units_list, key=lambda item: item["id"])

    def documents(self):
        """Return documents sorted newest-first with their page counts."""
        page_counts = {}
        for page in self.pages_list:
            did = page["document_id"]
            page_counts[did] = page_counts.get(did, 0) + 1
        rows = [{**doc, "page_count": page_counts.get(doc["id"], 0)} for doc in self.documents_list]
        return sorted(rows, key=lambda item: item["id"], reverse=True)

    def document_units(self, document_id):
        """Return parsed units for one document in source order."""
        doc = self.get_document(document_id)
        if not doc:
            return []
        units = [u for u in self.units_list if u["document_id"] == document_id]
        return [
            {
                **unit,
                "title": doc["title"],
                "document_number": doc["document_number"],
                "source_path": doc["source_path"],
            }
            for unit in sorted(units, key=lambda item: item["id"])
        ]

    def counts(self):
        """Return a summary dictionary of document, page, unit, and topic counts."""
        return {
            "documents": len(self.documents_list),
            "pages": len(self.pages_list),
            "units": len(self.units_list),
            "topics": len(self.topics_list),
        }

    def document_pages_with_metadata(self, document_id):
        """Return all pages for a document sorted by page_number."""
        pages = [dict(p) for p in self.pages_list if p["document_id"] == document_id]
        return sorted(pages, key=lambda item: item["page_number"])

    def find_document_by_path(self, path):
        """Find a document record matching the given normalized source path."""
        target = self._resolve_source_path(path)
        for doc in self.documents():
            if self._resolve_source_path(doc.get("source_path")) == target:
                return dict(doc)
        return None

    # ------------------------------------------------------------------
    # Topics, search, history, and saved results
    # ------------------------------------------------------------------

    def topics(self):
        """Return all topics sorted alphabetically by name."""
        counts = {}
        for link in self.unit_topics_list:
            counts.setdefault(link["topic_id"], set()).add(link["legal_unit_id"])
        rows = [{**topic, "unit_count": len(counts.get(topic["id"], ()))} for topic in self.topics_list]
        return sorted(rows, key=lambda item: item["name"])

    def topic_units(self, topic_id):
        """Return all legal units linked to a given topic ID."""
        rows = []
        for link in self.unit_topics_list:
            if link["topic_id"] != topic_id:
                continue
            unit = self.get_unit(link["legal_unit_id"])
            if not unit:
                continue
            doc = self.get_document(unit["document_id"]) or {}
            rows.append({
                **unit,
                "title": doc.get("title", ""),
                "document_number": doc.get("document_number", ""),
                "source_path": doc.get("source_path", ""),
            })
        return sorted(rows, key=lambda item: (-item["document_id"], item["id"]))

    @staticmethod
    def _score_tokens(tokens, phrase_text, query_tokens, match_mode):
        """Check token/phrase match and compute a relevance rank score."""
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

    @staticmethod
    def _matches_reference(unit, refs):
        """Return True if a legal unit matches extracted Article/Clause/Point coordinates."""
        if not refs:
            return True
        if "article" in refs:
            art_num = re.sub(r"^điều\s*", "", unit["article"], flags=re.IGNORECASE).strip().lower()
            if art_num != refs["article"].lower():
                return False
        if "clause" in refs and str(unit["clause"]).lower() != refs["clause"].lower():
            return False
        if "point" in refs and str(unit["point"]).lower() != refs["point"].lower():
            return False
        return True

    def _build_search_row(self, entity_type, record, doc, query_tokens, score):
        """Format a matched unit or page record into a search result dictionary."""
        is_unit = entity_type == "unit"
        return {
            "entity_type": entity_type,
            "entity_id": record["id"],
            "document_id": record["document_id"],
            "title": doc.get("title", ""),
            "document_number": doc.get("document_number", ""),
            "source_path": doc.get("source_path", ""),
            "effective_date": doc.get("effective_date", ""),
            "unit_type": record["unit_type"] if is_unit else "page",
            "heading": record["heading"] if is_unit else f"Trang {record['page_number']}",
            "chapter": record.get("chapter", "") if is_unit else "",
            "article": record.get("article", "") if is_unit else "",
            "clause": record.get("clause", "") if is_unit else "",
            "point": record.get("point", "") if is_unit else "",
            "content": record["content"],
            "page_number": record["start_page"] if is_unit else record["page_number"],
            "end_page": record["end_page"] if is_unit else record["page_number"],
            "legal_role": record.get("legal_role", "") if is_unit else "",
            "excerpt": _make_excerpt(record["content"], query_tokens),
            "rank": -score,
        }

    def _search_units(self, query_tokens, refs, match_mode, document_id, topic_id, unit_type, legal_role):
        """Search parsed legal units using the inverted index and Merge Sort."""
        candidate_ids = query_inverted_index(self._unit_inverted_index, query_tokens, match_mode)
        if candidate_ids is None:
            candidates = self.units_list
        else:
            candidates = [self.get_unit(uid) for uid in candidate_ids]

        allowed_topic_units = None
        if topic_id is not None:
            tid = int(topic_id)
            allowed_topic_units = {link["legal_unit_id"] for link in self.unit_topics_list if link["topic_id"] == tid}

        matches = []
        for unit in candidates:
            if unit is None:
                continue
            if document_id is not None and unit["document_id"] != int(document_id):
                continue
            if unit_type and unit["unit_type"] != unit_type:
                continue
            if legal_role and unit["legal_role"] != legal_role:
                continue
            if allowed_topic_units is not None and unit["id"] not in allowed_topic_units:
                continue
            if not self._matches_reference(unit, refs):
                continue
            tokens, phrase_text = self._unit_tokens.get(unit["id"], (set(), ""))
            matched, score = self._score_tokens(tokens, phrase_text, query_tokens, match_mode)
            if not matched:
                continue
            doc = self.get_document(unit["document_id"]) or {}
            matches.append(self._build_search_row("unit", unit, doc, query_tokens, score))
        return merge_sort(
            matches, key=lambda item: (item["rank"], -item["document_id"], item["page_number"], item["entity_id"])
        )

    def _search_pages(self, query_tokens, match_mode, document_id):
        """Fallback search across raw pages using the inverted index and Merge Sort."""
        candidate_ids = query_inverted_index(self._page_inverted_index, query_tokens, match_mode)
        candidates = self.pages_list if candidate_ids is None else [self.get_page(pid) for pid in candidate_ids]
        matches = []
        for page in candidates:
            if page is None:
                continue
            if document_id is not None and page["document_id"] != int(document_id):
                continue
            tokens, phrase_text = self._page_tokens.get(page["id"], (set(), ""))
            matched, score = self._score_tokens(tokens, phrase_text, query_tokens, match_mode)
            if not matched:
                continue
            doc = self.get_document(page["document_id"]) or {}
            matches.append(self._build_search_row("page", page, doc, query_tokens, score))
        return merge_sort(matches, key=lambda item: (item["rank"], -item["document_id"], item["page_number"]))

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
        """Search legal units via Inverted Index + Merge Sort, falling back to pages."""
        query = (query or "").strip()
        if match_mode not in VALID_MATCH_MODES:
            raise ValueError("Chế độ khớp tìm kiếm không hợp lệ")

        refs, text_query = _extract_reference(query)
        query_tokens = _tokenize(text_query)
        if not query_tokens and not refs and not (document_id or topic_id or unit_type or legal_role):
            return []

        unit_matches = self._search_units(
            query_tokens, refs, match_mode, document_id, topic_id, unit_type, legal_role
        )
        if unit_matches:
            return unit_matches[:limit]

        if topic_id or unit_type or legal_role or refs:
            return []
        return self._search_pages(query_tokens, match_mode, document_id)[:limit]
