from app.config import Settings


def test_default_cache_mode():
    assert Settings(_env_file=None).cache_mode in {"auto", "replay", "live"}
