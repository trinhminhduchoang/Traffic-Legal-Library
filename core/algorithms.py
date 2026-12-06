"""Search and indexing algorithms implemented explicitly for Traffic Legal Library."""


def merge_sort(items, key=None, reverse=False):
    """Sort a list using the O(n log n) divide-and-conquer Merge Sort algorithm."""
    items = list(items)
    if len(items) <= 1:
        return items

    mid = len(items) // 2
    left = merge_sort(items[:mid], key=key, reverse=reverse)
    right = merge_sort(items[mid:], key=key, reverse=reverse)
    return _merge(left, right, key=key, reverse=reverse)


def _merge(left, right, key=None, reverse=False):
    """Merge two sorted sub-lists into one sorted list."""
    merged = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        left_val = key(left[i]) if key else left[i]
        right_val = key(right[j]) if key else right[j]
        take_left = (left_val >= right_val) if reverse else (left_val <= right_val)
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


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
