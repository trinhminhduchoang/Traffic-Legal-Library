"""Find explicit links from amendment provisions to earlier legal provisions."""
import re
import unicodedata
from datetime import date


DOCUMENT_NUMBER_RE = re.compile(r"(?<!\d)(\d{1,4})\s*/\s*(\d{4})\s*/\s*n\s*d?\s*-?\s*cp\b", re.I)
AMENDMENT_ACTION_RE = re.compile(r"\b(?:sua doi|bo sung|thay the|bai bo)\b", re.I)
PROVISION_REFERENCE_RE = re.compile(
    r"(?:diem\s+([a-z])\s*,?\s*)?"
    r"(?:khoan\s+(\d{1,3}[a-z]?)\s*,?\s*)?"
    r"(?:cua\s+)?dieu\s+([0-9oIl]{1,3})",
    re.I,
)
LOCAL_PROVISION_RE = re.compile(
    r"(?:diem\s+([a-z])\s*,?\s*)?"
    r"khoan\s+(\d{1,3}[a-z]?)",
    re.I,
)


def _fold_text(value):
    folded = unicodedata.normalize("NFKD", str(value))
    return "".join(char for char in folded if not unicodedata.combining(char)).replace("Đ", "D").replace("đ", "d").lower()


def _canonical_number(number):
    translated = number.translate(str.maketrans({"o": "0", "O": "0", "I": "1", "l": "1"}))
    return str(int(translated))


def extract_document_numbers(text):
    """Return canonical Vietnamese decree identifiers found in selectable text."""
    numbers = []
    for match in DOCUMENT_NUMBER_RE.finditer(_fold_text(text)):
        number = f"{int(match.group(1))}/{match.group(2)}/NĐ-CP"
        if number not in numbers:
            numbers.append(number)
    return numbers


def extract_document_number(text):
    numbers = extract_document_numbers(text)
    return numbers[0] if numbers else ""


def extract_effective_date(text):
    """Extract the general effective date declared for a decree."""
    folded = _fold_text(text)
    match = re.search(
        r"nghi dinh nay co hieu luc thi hanh tu ngay\s+(\d{1,2})\s+thang\s+(\d{1,2})\s+nam\s+(\d{4})",
        folded,
    )
    if not match:
        return ""
    day, month, year = (int(value) for value in match.groups())
    try:
        return date(year, month, day).isoformat()
    except ValueError:
        return ""


def extract_amendment_targets(unit, default_article=""):
    """Extract explicit target provisions from an amendment heading.

    If a clause/point does not repeat 'Điều X', it inherits `default_article`
    from its parent article.
    """
    heading = (unit.get("content") or "").splitlines()[0].strip()
    folded = _fold_text(heading)
    source_heading = re.match(r"^\s*dieu\s+[0-9oIl]{1,3}\s*[.:,;)]?\s*", folded)
    if source_heading:
        folded = folded[source_heading.end():]
    if not AMENDMENT_ACTION_RE.search(folded):
        return []

    action = _amendment_action(folded)
    match = PROVISION_REFERENCE_RE.search(folded)
    if match:
        first_point, clause, article_number = match.groups()
        target_article = f"Điều {_canonical_number(article_number)}"
        prefix = folded[: match.end()]
    elif default_article:
        local_match = LOCAL_PROVISION_RE.search(folded)
        if not local_match:
            return []
        first_point, clause = local_match.groups()
        target_article = default_article
        prefix = folded[: local_match.end()]
    else:
        return []

    # Collect all points mentioned before 'khoản' / 'Điều' (e.g., "điểm d, điểm đ khoản 17").
    raw_prefix = unicodedata.normalize("NFKC", heading).lower()[: len(prefix) + (source_heading.end() if source_heading else 0)]
    points = re.findall(r"\bđiểm\s+([a-zđ])\b", raw_prefix)
    if not points:
        points = re.findall(r"\bdiem\s+([a-z])\b", prefix)
    if not points and first_point:
        points = [first_point]

    if points:
        return [
            {
                "article": target_article,
                "clause": clause or "",
                "point": pt,
                "unit_type": "point",
                "action": action,
                "evidence": heading,
            }
            for pt in dict.fromkeys(points)
        ]

    unit_type = "clause" if clause else "article"
    return [{
        "article": target_article,
        "clause": clause or "",
        "point": "",
        "unit_type": unit_type,
        "action": action,
        "evidence": heading,
    }]


def extract_amendment_target(unit, default_article=""):
    """Extract the first explicit target provision from an amendment heading."""
    targets = extract_amendment_targets(unit, default_article=default_article)
    return targets[0] if targets else None


def _amendment_action(text):
    folded = _fold_text(text)
    if re.search(r"\bbai bo\b", folded):
        return "repeals"
    if re.search(r"\bthay the\b", folded):
        return "replaces"
    if "sua doi" in folded:
        return "amends"
    return "supplements"
