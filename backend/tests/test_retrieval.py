from datetime import UTC, datetime

import pytest

from app.embed import DIMENSIONS
from app.ingest.documents import Chunk, ListedDocument, ParsedDocument
from app.ingest.store import mark_unlisted, replace_document
from app.retrieval.language import is_turkish
from app.retrieval.search import dense_search, full_text_search, reciprocal_rank_fusion
from app.retrieval.service import Retriever, Variant
from app.retrieval.translate import TranslationError

URL = "https://ncc.example.edu/ro/dorms"


def axis(index: int) -> list[float]:
    return [1.0 if position == index else 0.0 for position in range(DIMENSIONS)]


def store(conn, url, chunks_with_vectors):
    chunks = [chunk for chunk, _ in chunks_with_vectors]
    replace_document(
        conn,
        ListedDocument(url, "Dormitory Rules", "Regulations"),
        ParsedDocument("html", []),
        language="en",
        content_hash="x",
        pipeline_version="x",
        warnings=[],
        fetched_at=datetime.now(UTC),
        chunks=chunks,
        embeddings=[vector for _, vector in chunks_with_vectors],
    )


@pytest.fixture
def dorms(conn):
    store(
        conn,
        URL,
        [
            (Chunk(0, "Dormitory Rules", title_only=True), axis(0)),
            (Chunk(1, "Noise is punished.", article_number="1", article_title="Noise"), axis(0)),
            (Chunk(2, "Fees are paid yearly.", article_number="2"), axis(1)),
            (Chunk(3, "Students may appeal.", article_title="Appeals"), axis(2)),
        ],
    )
    return conn


class FakeEmbedder:
    def __init__(self, index):
        self.index = index
        self.texts = []

    def embed(self, texts):
        self.texts += texts
        return [axis(self.index) for _ in texts]


class FakeTranslator:
    def __init__(self, answer):
        self.answer = answer

    def to_english(self, text):
        if self.answer is None:
            raise TranslationError("down")
        return self.answer


class FakeReranker:
    def scores(self, question, passages):
        return [0.9 if "appeal" in passage else 0.1 for passage in passages]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("Yurttan atılırsam ne olur?", True),
        ("yurttan atilirsam ne olur", True),
        ("What happens if I am dismissed?", False),
        ("Is the ÖSYM score required?", False),
        ("yurt ucreti", True),
    ],
)
def test_is_turkish(question, expected):
    assert is_turkish(question) is expected


def test_fusion_prefers_items_found_by_both_searches():
    fused = reciprocal_rank_fusion([[1, 2, 3], [4, 3]])

    assert [chunk_id for chunk_id, _ in fused] == [3, 1, 4, 2]
    assert fused[0][1] == pytest.approx(1 / 63 + 1 / 62)


def test_searches_skip_title_only_chunks_and_unlisted_documents(dorms):
    store(dorms, URL + "-old", [(Chunk(0, "Noise was fine.", article_number="9"), axis(0))])
    mark_unlisted(dorms, [URL])

    dense = dense_search(dorms, axis(0), 10)
    assert [hit.article_number for hit in dense] == ["1", "2", None]
    assert dense[0].score == pytest.approx(1)
    assert [hit.article_number for hit in full_text_search(dorms, "dormitory noise?", 10)] == ["1"]


def test_full_text_search_without_usable_words_finds_nothing(dorms):
    assert full_text_search(dorms, "what is the ?", 10) == []


def test_hybrid_adds_full_text_matches_but_keeps_cosine_confidence(dorms):
    retriever = Retriever(FakeEmbedder(1), FakeTranslator(None), FakeReranker())
    result = retriever.search(dorms, "Can I appeal the fees?", Variant(full_text=True), 2)

    assert [hit.heading or hit.article_number for hit in result.hits] == ["2", "Appeals"]
    assert result.confidence == pytest.approx(1)


def test_only_turkish_questions_are_translated(dorms):
    embedder = FakeEmbedder(0)
    retriever = Retriever(embedder, FakeTranslator("noise at night"), FakeReranker())
    variant = Variant(full_text=True, translate=True)

    assert (
        retriever.search(dorms, "Gürültü yaparsam?", variant, 1).searched_text == "noise at night"
    )
    retriever.search(dorms, "What about the noise?", variant, 1)
    assert embedder.texts == ["noise at night", "What about the noise?"]


def test_failed_translation_falls_back_to_the_question(dorms):
    retriever = Retriever(FakeEmbedder(0), FakeTranslator(None), FakeReranker())
    result = retriever.search(dorms, "Gürültü yaparsam?", Variant(translate=True), 1)

    assert result.searched_text == "Gürültü yaparsam?"
    assert len(result.hits) == 1


def test_reranker_reorders_and_sets_the_confidence(dorms):
    retriever = Retriever(FakeEmbedder(0), FakeTranslator(None), FakeReranker())
    result = retriever.search(dorms, "Can I appeal?", Variant(rerank=True), 1)

    assert result.hits[0].heading == "Appeals"
    assert result.confidence == 0.9
