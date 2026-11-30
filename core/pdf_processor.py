"""Conservative parser for Vietnamese legal PDFs.

The parser preserves source wording. It identifies structure and amendment-note
candidates; it does not determine legal validity or legal effect.
"""
import re

CHAPTER_RE = re.compile(r"^(?:CHƯƠNG|CHUONG)\s+([IVXLCDM0-9]+)\b", re.I)
ARTICLE_RE = re.compile(r"^(?:Điều|Dieu)\s+(\d+[a-zA-Z]?)\s*[.:]?\s*(.*)$", re.I)
# In extracted PDFs, superscript footnote markers may be flattened into e.g. 3.8.
CLAUSE_FOOTNOTE_RE = re.compile(r"^(\d{1,3})[.)](\d{1,3})\s+(.+)$")
CLAUSE_RE = re.compile(r"^(\d{1,3})\s*[.,)]\s+(.+)$")
POINT_FOOTNOTE_RE = re.compile(r"^([a-zđ])[.)](\d{1,3})\s+(.+)$", re.I)
POINT_RE = re.compile(r"^([a-zđ])\s*[.,)]\s+(.+)$", re.I)
FOOTNOTE_RE = re.compile(r"^(\d{1,3})\s+(.+)$")
AMENDMENT_HINT_RE = re.compile(
    r"được\s+(?:sửa\s+đổi|bổ\s+sung|bãi\s+bỏ|thay\s+thế)|"
    r"sửa\s+đổi,?\s+bổ\s+sung|có\s+hiệu\s+lực\s+kể\s+từ|"
    r"được\s+bãi\s+bỏ|được\s+thay\s+thế", re.I)


def extract_pdf(path):
    """Extract selectable text per page and reject image-only or text-sparse scans."""
    import pymupdf
    with pymupdf.open(path) as pdf:
        pages = [page.get_text("text").strip() for page in pdf]
    extracted_chars = sum(len(page) for page in pages)
    minimum_chars = max(80, len(pages) * 20)
    if extracted_chars < minimum_chars:
        raise ValueError(
            "PDF không có đủ lớp văn bản để phân tích. Chương trình chỉ hỗ trợ PDF có thể chọn/copy chữ; "
            "PDF scan hoặc PDF chỉ chứa hình ảnh không được hỗ trợ."
        )
    return pages


def _is_amendment_footnote(line):
    m = FOOTNOTE_RE.match(line)
    return bool(m and AMENDMENT_HINT_RE.search(m.group(2)))


def parse_legal_units(pages, return_report=False):
    """Parse Article/Clause/Point units while retaining exact source text.

    Returns a list by default for backward compatibility. With return_report=True,
    returns (units, report). Footnote references such as ``3.8`` are interpreted as
    clause 3 + footnote 8 only when followed by whitespace and clause text.
    """
    units=[]
    chapter=article=article_title=clause=point=""
    buffer=[]; start_page=end_page=1; current_type="article"; current_refs=[]
    footnotes={}; active_note=None
    report={"pages_processed":len(pages),"chapters":0,"articles":0,"clauses":0,
            "points":0,"amendment_notes_detected":0,"unlinked_amendment_notes":[],
            "warnings":[]}

    def flush():
        nonlocal buffer, current_refs
        content="\n".join(buffer).strip()
        if content:
            units.append({"chapter":chapter,"article":article,"clause":clause,
                "point":point,"heading":article_title,"content":content,
                "page":start_page,"end_page":end_page,"unit_type":current_type,
                "footnote_refs":sorted(set(current_refs)),"amendment_notes":[],
                "amendment_status":"none"})
        buffer=[]; current_refs=[]

    def begin(kind,page_no,line,new_clause=None,new_point=None,footnote_ref=None):
        nonlocal start_page,end_page,current_type,clause,point,current_refs
        current_type=kind; start_page=end_page=page_no
        if new_clause is not None: clause=new_clause
        if new_point is not None: point=new_point
        current_refs=[]
        if footnote_ref: current_refs.append(str(footnote_ref))
        buffer.append(line)

    for page_no,page_text in enumerate(pages,1):
        active_note=None
        for raw in page_text.splitlines():
            line=raw.strip()
            if not line: continue
            # Use a cleaned copy only for structure detection; retain the original source line.
            detect_line = re.sub(r"^[|_·.,;:—-]+\s*(?=[0-9a-zA-ZđĐ])", "", line)
            # Ignore a standalone printed page number; the PDF page index is authoritative.
            if detect_line == str(page_no): continue

            # Footnote blocks are kept separately and never merged into legal-unit content.
            fm=FOOTNOTE_RE.match(detect_line)
            if fm and _is_amendment_footnote(detect_line):
                active_note=fm.group(1)
                footnotes.setdefault(active_note,[]).append(fm.group(2).strip())
                report["amendment_notes_detected"] += 1
                continue
            if active_note and not CHAPTER_RE.match(detect_line) and not ARTICLE_RE.match(detect_line):
                # Continuation line of the current amendment footnote.
                if not CLAUSE_RE.match(detect_line) and not POINT_RE.match(detect_line):
                    footnotes[active_note].append(line)
                    continue
                active_note=None

            m_ch=CHAPTER_RE.match(detect_line); m_art=ARTICLE_RE.match(detect_line)
            m_cf=CLAUSE_FOOTNOTE_RE.match(detect_line); m_c=CLAUSE_RE.match(detect_line)
            m_pf=POINT_FOOTNOTE_RE.match(detect_line); m_p=POINT_RE.match(detect_line)

            if m_ch:
                flush(); chapter=line; article=article_title=clause=point=""
                report["chapters"] += 1; continue
            if m_art:
                flush(); article=f"Điều {m_art.group(1)}"; article_title=m_art.group(2).strip()
                clause=point=""; begin("article",page_no,line)
                report["articles"] += 1; continue
            if article and m_cf:
                flush(); begin("clause",page_no,line,new_clause=m_cf.group(1),new_point="",footnote_ref=m_cf.group(2))
                report["clauses"] += 1; continue
            if article and m_c:
                flush(); begin("clause",page_no,line,new_clause=m_c.group(1),new_point="")
                report["clauses"] += 1; continue
            if article and clause and m_pf:
                flush(); begin("point",page_no,line,new_point=m_pf.group(1).lower(),footnote_ref=m_pf.group(2))
                report["points"] += 1; continue
            if article and clause and m_p:
                flush(); begin("point",page_no,line,new_point=m_p.group(1).lower())
                report["points"] += 1; continue

            if buffer:
                buffer.append(line); end_page=page_no
            elif article:
                begin("article",page_no,line)

    flush()
    # Attach notes only to units that explicitly carry the matching footnote marker.
    linked=set()
    for unit in units:
        for ref in unit["footnote_refs"]:
            if ref in footnotes:
                note=" ".join(footnotes[ref])
                unit["amendment_notes"].append({"reference":ref,"text":note})
                unit["amendment_status"]="note_detected_unverified"
                linked.add(ref)
    report["unlinked_amendment_notes"]=[{"reference":k,"text":" ".join(v)} for k,v in footnotes.items() if k not in linked]
    report["units_total"]=len(units)
    report["footnote_references_linked"]=sum(len(u["amendment_notes"]) for u in units)
    if not units:
        report["warnings"].append("No legal structure was recognized. Check whether the PDF contains a selectable text layer.")
    if report["amendment_notes_detected"] and not report["footnote_references_linked"]:
        report["warnings"].append("Amendment notes were detected but could not be linked to a recognized provision.")
    return (units,report) if return_report else units
