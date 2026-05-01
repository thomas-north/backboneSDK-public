"""Stopwords — common English words to exclude from analysis. (No bugs here.)"""

STOPWORDS = {
    "a", "an", "the", "and", "or", "but", "in", "on", "at", "to", "for",
    "of", "with", "by", "from", "is", "are", "was", "were", "be", "been",
    "it", "its", "this", "that", "these", "those",
}


def remove_stopwords(words: list) -> list:
    return [w for w in words if w.lower() not in STOPWORDS]
