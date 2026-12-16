import pytest

import server


@pytest.mark.parametrize(
    ("raw", "seconds"),
    [
        ("", None),
        ("   ", None),
        ("15", 15.0),
        ("1:20", 80.0),
        ("1:05.4", 65.4),
        ("1:02:03", 3723.0),
    ],
)
def test_parse_time(raw, seconds):
    assert server.parse_time(raw) == seconds


def test_parse_time_rejects_bad_minutes():
    with pytest.raises(ValueError, match="under 60"):
        server.parse_time("1:60")


@pytest.mark.parametrize("raw", ["-1", "-0:05", "-1:20"])
def test_parse_time_rejects_negative(raw):
    with pytest.raises(ValueError, match="Couldn't read the time"):
        server.parse_time(raw)


def test_resolve_span_plus_duration():
    start, end = server.resolve_span("1:00", "+15", "Clip 1")
    assert start == 60
    assert end == 75


def test_resolve_span_plus_without_start():
    start, end = server.resolve_span("", "+1:30", "Clip 1")
    assert start is None
    assert end == 90


def test_resolve_span_rejects_plus_on_start():
    with pytest.raises(ValueError, match="end box"):
        server.resolve_span("+15", "1:00", "Clip 1")


def test_resolve_span_rejects_end_before_start():
    with pytest.raises(ValueError, match="before it starts"):
        server.resolve_span("1:00", "0:30", "Clip 1")


def test_resolve_span_rejects_same_in_and_out():
    with pytest.raises(ValueError, match="before it starts"):
        server.resolve_span("0:10", "0:10", "Clip 1")


def test_check_span_allows_in_range():
    server.check_span(1.0, 4.0, 19.0, "Clip 1")


def test_check_span_allows_end_at_duration():
    server.check_span(10.0, 19.0, 19.0, "Clip 1")


def test_check_span_rejects_in_past_end():
    with pytest.raises(ValueError, match="in point is past"):
        server.check_span(20.0, 21.0, 19.0, "Clip 1")


def test_check_span_rejects_out_past_end():
    with pytest.raises(ValueError, match="out point is past"):
        server.check_span(0.0, 40.0, 19.0, "Clip 1")


def test_check_span_rejects_reversed():
    with pytest.raises(ValueError, match="before it starts"):
        server.check_span(12.0, 8.0, 19.0, "Clip 1")


def test_check_span_rejects_negative_start():
    with pytest.raises(ValueError, match="before 0:00"):
        server.check_span(-1.0, 4.0, 19.0, "Clip 1")


def test_check_span_allows_end_just_past_duration():
    server.check_span(0.0, 19.04, 19.0, "Clip 1")


def test_check_span_rejects_end_past_slack():
    with pytest.raises(ValueError, match="out point is past"):
        server.check_span(0.0, 19.06, 19.0, "Clip 1")


def test_resolve_span_blank_means_whole_video():
    start, end = server.resolve_span("", "", "Clip 1")
    assert start is None
    assert end is None


def test_safe_name_strips_bad_characters():
    assert server.safe_name('soul/dress:one', "mp4") == "souldressone.mp4"


def test_safe_name_keeps_unicode():
    assert server.safe_name("café クリップ", "wav") == "café クリップ.wav"
