from app.rag.chunker import chunk_text


def test_empty_text():
    assert chunk_text("") == []
    assert chunk_text("   ") == []


def test_short_text_is_one_chunk():
    assert chunk_text(" hello ") == ["hello"]


def test_long_text_overlaps():
    text = "abcdefghij"
    assert chunk_text(text, chunk_size=4, overlap=2) == ["abcd", "cdef", "efgh", "ghij"]
