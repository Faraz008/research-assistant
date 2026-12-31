import pytest

from app.agents.planner import Plan


def test_rejects_sentence_queries():
    with pytest.raises(ValueError):
        Plan(sub_questions=["a", "b", "c"], search_queries=["one", "two words"])
