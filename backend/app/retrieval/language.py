import re

_TURKISH_LETTERS = set("çğıöşüÇĞİÖŞÜ")
_ENGLISH_WORDS = set(
    """
    the a an is are was do does did can could will would should what when where who which
    how why i my me you he she it we they if in on at to of for from and or not be get have
    has there with after before many much long need take
    """.split()
)
# Also without Turkish letters, because that is how many people type.
_TURKISH_WORDS = set(
    """
    ve bir bu ne mi mu nasil nedir neler nelerdir kac kaci hangi kim kimler nerede zaman
    icin ile var yok olur oluyor olmali gerekiyor lazim ders dersten donem sinav not
    ortalama ortalamam yurt yurtta yurttan okul okula hazirlik en az fazla ama sonra once
    daha
    """.split()
)


def is_turkish(question: str) -> bool:
    """Guess the language of a short question.

    With no evidence either way the answer is True: translating an English question is harmless,
    while searching English documents with a Turkish one is not.
    """
    words = re.findall(r"\w+", question)
    turkish = sum(
        word.lower() in _TURKISH_WORDS or not _TURKISH_LETTERS.isdisjoint(word) for word in words
    )
    english = sum(word.lower() in _ENGLISH_WORDS for word in words)
    return turkish >= english
