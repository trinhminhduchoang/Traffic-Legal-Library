"""Map common citizen wording to explainable traffic-law search queries."""
import unicodedata


SCENARIOS = [
    {
        "label": "Chạy xe dưới ảnh hưởng rượu bia",
        "topic": "Alcohol limits",
        "keywords": ("nồng độ cồn", "rượu bia", "hơi thở"),
        "search_query": "nồng độ cồn",
        "summary": "Tìm quy định về nồng độ cồn, mức cấm và hành vi liên quan.",
    },
    {
        "label": "Đi sai chiều",
        "topic": "Wrong-way driving",
        "keywords": ("đi ngược chiều", "đi sai chiều", "chạy ngược chiều"),
        "search_query": "đi ngược chiều",
        "summary": "Tìm quy định về đường một chiều, hướng lưu thông và trường hợp tránh nhau.",
    },
    {
        "label": "Không chấp hành đèn đỏ",
        "topic": "Red-light violations",
        "keywords": ("đèn đỏ", "vượt đèn đỏ", "quá đèn đỏ", "không chấp hành đèn"),
        "search_query": "tín hiệu đèn đỏ",
        "summary": "Tìm quy định về dừng lại, đi qua và chấp hành tín hiệu đèn.",
    },
    {
        "label": "Chạy quá tốc độ",
        "topic": "Speed limits",
        "keywords": ("quá tốc độ", "vượt tốc độ", "chạy nhanh", "tốc độ tối đa"),
        "search_query": "tốc độ tối đa",
        "summary": "Tìm quy định về tốc độ tối đa, tối thiểu và khoảng cách an toàn.",
    },
    {
        "label": "Không đội mũ bảo hiểm",
        "topic": "Helmet requirements",
        "keywords": ("không đội mũ", "đội mũ", "mũ bảo hiểm"),
        "search_query": "mũ bảo hiểm",
        "summary": "Tìm quy định về đội mũ bảo hiểm khi điều khiển xe.",
    },
    {
        "label": "Dừng hoặc đỗ sai chỗ",
        "topic": "Stopping and parking",
        "keywords": ("dừng sai", "đỗ sai", "dừng xe", "đỗ xe"),
        "search_query": "dừng đỗ",
        "summary": "Tìm quy định về nơi được dừng xe, đỗ xe và hành vi cấm.",
    },
]


def normalize_text(value):
    """Fold Vietnamese diacritics and normalize whitespace for matching."""
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(char for char in text if not unicodedata.combining(char))
    return " ".join(text.lower().replace("đ", "d").replace("Đ", "d").split())


def resolve_simple_query(query):
    """Resolve citizen wording to a scenario without making a legal conclusion."""
    normalized = normalize_text(query)
    if not normalized:
        return None
    for scenario in SCENARIOS:
        if any(normalize_text(keyword) in normalized for keyword in scenario["keywords"]):
            return dict(scenario)
    return None
