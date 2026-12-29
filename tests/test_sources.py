from app.schemas import Paper
from app.sources.combine import dedupe
from app.sources.openalex import rebuild_abstract


def test_rebuild_abstract():
    assert rebuild_abstract({"world": [1], "hello": [0]}) == "hello world"


def test_dedupe_ignores_case_and_punctuation():
    a = Paper(title="A Study!", abstract="x", url="u", source="t")
    b = a.model_copy(update={"title": "a study"})
    assert len(dedupe([a, b])) == 1
