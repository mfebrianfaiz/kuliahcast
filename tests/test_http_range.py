import pytest

from app.api.http_range import (
    ByteRange, RangeNotSatisfiableError, audio_response, content_disposition, parse_range, safe_filename,
)


def test_no_header_means_full_content():
    assert parse_range(None, 100) is None
    assert parse_range("garbage", 100) is None


def test_open_ended_and_bounded_ranges():
    assert parse_range("bytes=0-", 100) == ByteRange(0, 99)
    assert parse_range("bytes=10-19", 100) == ByteRange(10, 19)
    assert parse_range("bytes=90-500", 100) == ByteRange(90, 99)


def test_suffix_range():
    assert parse_range("bytes=-30", 100) == ByteRange(70, 99)
    assert parse_range("bytes=-500", 100) == ByteRange(0, 99)


@pytest.mark.parametrize("header", ["bytes=100-", "bytes=50-10", "bytes=-0"])
def test_unsatisfiable_ranges(header):
    with pytest.raises(RangeNotSatisfiableError):
        parse_range(header, 100)


def test_response_codes_and_headers():
    data = bytes(range(100))
    full = audio_response(data, None, "audio/ogg")
    assert full.status_code == 200 and full.headers["accept-ranges"] == "bytes"

    part = audio_response(data, "bytes=10-19", "audio/ogg")
    assert part.status_code == 206
    assert part.headers["content-range"] == "bytes 10-19/100"
    assert part.body == data[10:20]

    assert audio_response(data, "bytes=500-", "audio/ogg").status_code == 416


def test_filename_disposition_inline_and_attachment():
    inline = audio_response(b"x", None, "audio/ogg", "Materi - 01 Bab.ogg")
    assert inline.headers["content-disposition"].startswith("inline;")
    download = audio_response(b"x", None, "audio/ogg", "Materi - 01 Bab.ogg", attachment=True)
    assert download.headers["content-disposition"].startswith("attachment;")
    assert "filename*=UTF-8''Materi%20-%2001%20Bab.ogg" in download.headers["content-disposition"]


def test_non_ascii_filename_is_percent_encoded():
    header = content_disposition("attachment", "Pengantar Sistem – Bab 1 é.ogg")
    assert header.isascii() and "filename*=UTF-8''" in header


def test_safe_filename_strips_forbidden_characters():
    assert safe_filename('a/b:c*d?"e<f>g|h') == "a b c d e f g h"
    assert safe_filename("   ") == "audio"
