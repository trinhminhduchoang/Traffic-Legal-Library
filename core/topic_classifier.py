"""Explainable rule-based topic suggestions; this is not an LLM."""
import re

KEYWORDS = {
    "Red-light violations": ["đèn đỏ", "tín hiệu đèn màu đỏ", "không chấp hành tín hiệu đèn", "không chấp hành đèn tín hiệu"],
    "Wrong-way driving": ["đi ngược chiều", "đi vào đường ngược chiều", "đi ngược chiều trên đường", "đi vào đường một chiều"],
    "Speed limits": ["tốc độ tối đa cho phép", "tốc độ tối thiểu cho phép", "quy định về tốc độ", "tốc độ phù hợp", "tốc độ, khoảng cách", "vượt quá tốc độ", "quá tốc độ quy định", "điều chỉnh tốc độ", "giới hạn tốc độ"],
    "Alcohol limits": ["nồng độ cồn", "hơi thở có nồng độ cồn", "máu có nồng độ cồn"],
    "Helmet requirements": ["mũ bảo hiểm", "đội mũ bảo hiểm"],
    "Mobile phone use": ["điện thoại", "thiết bị di động", "thiết bị liên lạc"],
    "Stopping and parking": ["dừng xe", "đỗ xe", "dừng, đỗ", "dừng và đỗ"],
    "Driving licences": ["giấy phép lái xe", "không có giấy phép", "hạng giấy phép lái xe"],
    "Traffic signals and signs": ["tín hiệu giao thông", "tín hiệu đèn giao thông", "đèn tín hiệu", "biển báo hiệu", "vạch kẻ đường"]
}

ROLE_PATTERNS = [
    ("Exception / permission", r"trừ trường hợp|ngoại trừ|được phép|được quyền"),
    ("Prohibition", r"không được|nghiêm cấm|cấm\s|bị cấm|là cấm đi"),
    ("Obligation", r"phải\s|có trách nhiệm|có nghĩa vụ"),
    ("Procedure", r"trình tự|thủ tục|hồ sơ|thời hạn"),
    ("Definition / scope", r"là .*được hiểu|được hiểu là|bao gồm")
]

def infer_legal_role(text):
    """Infer the legal role (Prohibition, Obligation, etc.) from Vietnamese text."""
    s = re.sub(r"\s+", " ", text.lower())
    for role, pattern in ROLE_PATTERNS:
        if re.search(pattern, s):
            return role
    return "General rule / review"

def classify_units(units, topic_rows):
    """Classify units using their own text and nearest article/clause context."""
    id_by_name = {r["name"]: r["id"] for r in topic_rows}
    article_context = {}
    clause_context = {}
    for unit in units:
        kind = unit.get("unit_type", "article")
        article = unit.get("article", "")
        clause = unit.get("clause", "")
        own = unit.get("content", "") or unit.get("heading", "")
        if kind == "article":
            article_context[article] = own
            clause_context.pop(article, None)
        elif kind == "clause":
            clause_context[(article, clause)] = own
        parent_parts = []
        if kind in ("clause", "point") and article_context.get(article):
            parent_parts.append(article_context[article])
        if kind == "point" and clause_context.get((article, clause)):
            parent_parts.append(clause_context[(article, clause)])
        context = " ".join(parent_parts)
        combined = (own + " " + context).lower()
        normalized = re.sub(r"\s+", " ", combined)
        own_role = infer_legal_role(own)
        context_role = infer_legal_role(context) if context else "General rule / review"
        unit["topics"] = []
        for name, terms in KEYWORDS.items():
            if name not in id_by_name or not any(term in normalized for term in terms):
                continue
            if name == "Wrong-way driving":
                exclusions = ("tránh xe đi ngược chiều", "nhường đường cho xe đi ngược chiều",
                              "hai xe đi ngược chiều tránh nhau", "không gây cản trở")
                if any(phrase in normalized for phrase in exclusions) or infer_legal_role(normalized) == "Exception / permission":
                    continue
                if "đi ngược chiều" in normalized and not any(
                    phrase in normalized for phrase in ("đi vào đường ngược chiều", "đi ngược chiều trên đường", "đi vào đường một chiều")
                ) and "đi ngược chiều" not in own.lower():
                    continue
            unit["topics"].append(id_by_name[name])
        unit["classification_context"] = "parent_context" if parent_parts and any(term in context.lower() for terms in KEYWORDS.values() for term in terms) else "direct"
        unit["classification_context_text"] = context
        unit["legal_role"] = own_role if own_role != "General rule / review" else context_role
        unit["legal_role_source"] = "direct" if own_role != "General rule / review" else ("parent_context" if context_role != "General rule / review" else "unclassified")
    return units
