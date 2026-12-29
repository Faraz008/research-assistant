from app import cache


def test_second_call_is_skipped(monkeypatch, tmp_path):
    monkeypatch.setattr(cache.settings, "cache_dir", str(tmp_path))
    monkeypatch.setattr(cache.settings, "cache_mode", "auto")
    calls = []

    def fetch():
        calls.append(1)
        return {"ok": True}

    cache.cached("t", {"q": 1}, fetch)
    cache.cached("t", {"q": 1}, fetch)
    assert len(calls) == 1
