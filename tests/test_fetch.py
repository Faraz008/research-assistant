import pytest

from app.fetch.extract import check_url, chunk


def test_blocks_local_address():
    with pytest.raises(ValueError):
        check_url("http://127.0.0.1/admin")


def test_chunks_keep_location_and_size():
    chunks = chunk([["page 1", "a" * 5000], ["page 2", "b" * 100]])
    assert chunks[0][0] == "page 1"
    assert all(len(text) <= 3100 for _, text in chunks)
