import re

_TURKISH = {"ve", "bir", "bu", "için", "ile", "veya", "olarak", "madde"}
_ENGLISH = {"the", "of", "and", "to", "in", "is", "or", "article"}


def detect_language(text: str) -> str:
    """Tell Turkish from English by common words. The site's lang attribute is not reliable."""
    words = re.findall(r"\w+", text.lower())
    turkish = sum(word in _TURKISH for word in words)
    english = sum(word in _ENGLISH for word in words)
    return "tr" if turkish > english else "en"
