import pytest

from ai_platform.core.chunking import (
    ChunkerFactory,
    VanillaChunker,
    SlidingChunker,
    PageChunker,
    SemanticChunker,
)


@pytest.mark.parametrize(
    "chunker_type,expected_cls",
    [
        ("vanilla", VanillaChunker),
        ("sliding", SlidingChunker),
        ("page", PageChunker),
        ("semantic", SemanticChunker),
    ],
)
def test_chunker_factory_returns_expected_class(chunker_type, expected_cls):
    chunker = ChunkerFactory.create_chunker(chunker_type)
    assert isinstance(chunker, expected_cls)


def test_chunker_factory_unknown_returns_none():
    assert ChunkerFactory.create_chunker("does-not-exist") is None


def test_available_chunkers_contains_all_registered():
    available = set(ChunkerFactory.get_available_chunkers())
    assert {"vanilla", "sliding", "page", "semantic"} <= available
