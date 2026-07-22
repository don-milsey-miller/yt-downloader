from youtube_downloader.transcriber import _paragraphs


def test_paragraphs_groups_segments_without_losing_text() -> None:
    segments = ["First sentence.", "Second sentence.", "Third sentence."]
    paragraphs = _paragraphs(segments, target_length=32)
    assert paragraphs == ["First sentence. Second sentence.", "Third sentence."]
    assert " ".join(paragraphs) == " ".join(segments)
