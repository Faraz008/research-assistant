from pydantic import BaseModel

from app.providers import llm


class Out(BaseModel):
    n: int


def test_invalid_json_is_repaired(monkeypatch, tmp_path):
    replies = iter(["not json", '{"n": 2}'])

    monkeypatch.setattr(llm.settings, "cache_dir", str(tmp_path))
    monkeypatch.setattr(llm.settings, "cache_mode", "live")

    monkeypatch.setitem(
        llm.PROVIDERS,
        "fake",
        lambda *args: (next(replies), 1, 1),
    )
    monkeypatch.setitem(llm.MIN_GAP, "fake", 0)

    assert llm.ask("s", "p", Out, provider="fake").n == 2
