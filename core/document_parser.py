"""Pure-Python text reader and structural parser for Vietnamese legal documents."""
from datetime import date
from pathlib import Path
import re

from core.simple_query import normalize_text

CHAPTER_RE = re.compile(r"^(?:CHƯƠNG|CHUONG)\s+([IVXLCDM0-9]+)\b", re.I)
ARTICLE_RE = re.compile(r"^(?:Điều|Dieu)\s+(\d+[a-zA-Z]?)\s*[.:]?\s*(.*)$", re.I)
CLAUSE_FOOTNOTE_RE = re.compile(r"^(\d{1,3})[.)](\d{1,3})\s+(.+)$")
CLAUSE_RE = re.compile(r"^(\d{1,3})\s*[.,)]\s+(.+)$")
POINT_FOOTNOTE_RE = re.compile(r"^([a-zđ])[.)](\d{1,3})\s+(.+)$", re.I)
POINT_RE = re.compile(r"^([a-zđ])\s*[.,)]\s+(.+)$", re.I)
FOOTNOTE_RE = re.compile(r"^(\d{1,3})\s+(.+)$")
PAGE_MARKER_RE = re.compile(r"^\s*(?:===|---)\s*(?:TRANG|PAGE)\s+\d+\s*(?:===|---)\s*$", re.I | re.M)
DOCUMENT_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,4})\s*/\s*(\d{4})\s*/\s*n\s*d?\s*-?\s*cp\b", re.I)
AMENDMENT_HINT_RE = re.compile(
    r"được\s+(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)|"
    r"sửa\s+đổi,?\s+bổ\s+sung|có\s+hiệu\s+lực\s+kể\s+từ|"
    r"được\s+bãi\s+bỏ|được\s+thay\s+thế",
    re.I,
)


def extract_document_number(text):
    """Extract canonical decree identifier (e.g., 168/2024/NĐ-CP) from text."""
    match = DOCUMENT_NUMBER_RE.search(normalize_text(text))
    if not match:
        return ""
    return f"{int(match.group(1))}/{match.group(2)}/NĐ-CP"


def extract_effective_date(text):
    """Extract the effective date declared in a decree when present."""
    match = re.search(
        r"nghi dinh nay co hieu luc thi hanh tu ngay\s+(\d{1,2})\s+thang\s+(\d{1,2})\s+nam\s+(\d{4})",
        normalize_text(text),
    )
    if not match:
        return ""
    day, month, year = (int(value) for value in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def _read_text_with_fallback(file_path):
    """Read a text file across common UTF/Vietnamese encodings."""
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "cp1258"):
        try:
            return file_path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("Không đọc được mã chữ của tệp văn bản. Hãy lưu tệp ở định dạng UTF-8 (.txt).")


def _split_pages(normalized_text):
    """Split normalized text into pages using page markers or form feeds."""
    matches = list(PAGE_MARKER_RE.finditer(normalized_text))
    if matches:
        pages = []
        leading = normalized_text[: matches[0].start()].strip()
        if leading:
            pages.append(leading)
        for index, match in enumerate(matches):
            start = match.end()
            end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized_text)
            pages.append(normalized_text[start:end].strip())
        return pages

    if "\f" in normalized_text:
        pages = [part.strip() for part in normalized_text.split("\f")]
        while pages and not pages[-1]:
            pages.pop()
        return pages

    stripped = normalized_text.strip()
    return [stripped] if stripped else []


def extract_text_file(path):
    """Read a text document and split it into page strings cleanly."""
    raw_text = _read_text_with_fallback(Path(path))
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n")
    pages = _split_pages(normalized)
    if not any(pages):
        raise ValueError("Tệp văn bản không có nội dung.")
    return pages


def _is_amendment_footnote(line):
    """Return True if a line looks like a numbered amendment footnote."""
    match = FOOTNOTE_RE.match(line)
    return bool(match and AMENDMENT_HINT_RE.search(match.group(2)))


def _flush_unit(state, units):
    """Save the buffered lines as a completed legal unit record."""
    content = "\n".join(state["buffer"]).strip()
    if content:
        units.append({
            "chapter": state["chapter"],
            "article": state["article"],
            "clause": state["clause"],
            "point": state["point"],
            "heading": state["article_title"],
            "content": content,
            "page": state["start_page"],
            "end_page": state["end_page"],
            "unit_type": state["current_type"],
        })
    state["buffer"] = []


def _begin_unit(state, kind, page_no, line, new_clause=None, new_point=None):
    """Start buffering a new Article, Clause, or Point unit."""
    state["current_type"] = kind
    state["start_page"] = page_no
    state["end_page"] = page_no
    if new_clause is not None:
        state["clause"] = new_clause
    if new_point is not None:
        state["point"] = new_point
    state["buffer"].append(line)


def _process_line(state, units, report, page_no, line):
    """Classify one line into chapter/article/clause/point structure or body continuation."""
    detect_line = re.sub(r"^[|_·.,;:—-]+\s*(?=[0-9a-zA-ZđĐ])", "", line)
    if detect_line == str(page_no):
        return

    if _is_amendment_footnote(detect_line):
        state["active_note"] = True
        return
    if state["active_note"] and not CHAPTER_RE.match(detect_line) and not ARTICLE_RE.match(detect_line):
        if not CLAUSE_RE.match(detect_line) and not POINT_RE.match(detect_line):
            return
        state["active_note"] = False

    m_ch = CHAPTER_RE.match(detect_line)
    if m_ch:
        _flush_unit(state, units)
        state["chapter"] = line
        state["article"] = state["article_title"] = state["clause"] = state["point"] = ""
        report["chapters"] += 1
        return

    m_art = ARTICLE_RE.match(detect_line)
    if m_art:
        _flush_unit(state, units)
        state["article"] = f"Điều {m_art.group(1)}"
        state["article_title"] = m_art.group(2).strip()
        state["clause"] = ""
        state["point"] = ""
        _begin_unit(state, "article", page_no, line)
        report["articles"] += 1
        return

    if state["article"]:
        m_clause = CLAUSE_FOOTNOTE_RE.match(detect_line) or CLAUSE_RE.match(detect_line)
        if m_clause:
            _flush_unit(state, units)
            _begin_unit(state, "clause", page_no, line, new_clause=m_clause.group(1), new_point="")
            report["clauses"] += 1
            return

    if state["article"] and state["clause"]:
        m_point = POINT_FOOTNOTE_RE.match(detect_line) or POINT_RE.match(detect_line)
        if m_point:
            _flush_unit(state, units)
            _begin_unit(state, "point", page_no, line, new_point=m_point.group(1).lower())
            report["points"] += 1
            return

    if state["buffer"]:
        state["buffer"].append(line)
        state["end_page"] = page_no
    elif state["article"]:
        _begin_unit(state, "article", page_no, line)


def parse_legal_units(pages, return_report=False):
    """Parse Chapter -> Article -> Clause -> Point units while keeping exact source text."""
    units = []
    report = {"pages_processed": len(pages), "chapters": 0, "articles": 0, "clauses": 0, "points": 0}
    state = {
        "chapter": "",
        "article": "",
        "article_title": "",
        "clause": "",
        "point": "",
        "buffer": [],
        "start_page": 1,
        "end_page": 1,
        "current_type": "article",
        "active_note": False,
    }

    for page_no, page_text in enumerate(pages, 1):
        state["active_note"] = False
        for raw in page_text.splitlines():
            line = raw.strip()
            if line:
                _process_line(state, units, report, page_no, line)

    _flush_unit(state, units)
    report["units_total"] = len(units)
    return (units, report) if return_report else units
