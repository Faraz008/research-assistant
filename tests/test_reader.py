from app.agents.reader import locate


def test_quote_must_exist():
    chunks = [("page 2", "Retrieval reduces unsupported\nanswers in our tests.")]
    assert locate("Retrieval reduces unsupported answers", chunks)[0] == "page 2"
    assert locate("Retrieval removes all hallucinations", chunks) is None
