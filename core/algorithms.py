"""Search and indexing algorithms implemented explicitly for TrafficLaw Library."""


def binary_search_by_id(sorted_records, target_id):
    """Find a record by integer 'id' in an ascending ID-sorted list in O(log n) time."""
    if target_id is None:
        return None

    low = 0
    high = len(sorted_records) - 1
    while low <= high:
        mid = (low + high) // 2
        current_id = sorted_records[mid]["id"]
        if current_id == target_id:
            return sorted_records[mid]
        if current_id < target_id:
            low = mid + 1
        else:
            high = mid - 1
    return None


def build_inverted_index(records, tokens_getter):
    """Map each normalized token to the set of record IDs containing that token."""
    index = {}
    for record in records:
        record_id = record["id"]
        for token in tokens_getter(record):
            index.setdefault(token, set()).add(record_id)
    return index


def query_inverted_index(index, query_tokens, match_mode):
    """Return candidate record IDs matching query_tokens under 'all', 'any', or 'phrase'."""
    if not query_tokens:
        return None

    posting_lists = [index.get(token, set()) for token in query_tokens]
    if match_mode == "any":
        candidates = set()
        for posting in posting_lists:
            candidates |= posting
        return candidates

    # Both 'all' and 'phrase' require every query token to appear in the candidate.
    if any(not posting for posting in posting_lists):
        return set()
    ordered_postings = sorted(posting_lists, key=len)
    candidates = set(ordered_postings[0])
    for posting in ordered_postings[1:]:
        candidates &= posting
        if not candidates:
            break
    return candidates
