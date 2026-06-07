from scripts.ingest import chunk_text


def test_chunk_text_overlap():
    text = 'a' * 2000
    chunks = chunk_text(text, chunk_size=500, overlap=100)
    assert len(chunks) > 1
    assert all(len(chunk) <= 500 for chunk in chunks)
