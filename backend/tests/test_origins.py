"""Which browser origins may change data or open a learning session (Phase 9)."""

import pytest

from app.core.origins import origin_allowed

LISTED = ["http://localhost:5173"]


def allowed(origin, host="calm-river-sky.trycloudflare.com", *, same=True):
    return origin_allowed(origin, host, allowed=LISTED, allow_same_origin=same)


def test_no_origin_is_not_a_browser_page():
    assert allowed(None)


def test_listed_origin():
    assert allowed("http://localhost:5173", host="localhost:8000")


@pytest.mark.parametrize(
    "origin",
    [
        "https://calm-river-sky.trycloudflare.com",
        "https://CALM-RIVER-SKY.trycloudflare.com",
        "http://calm-river-sky.trycloudflare.com",  # the scheme is not part of Host
    ],
)
def test_same_address_as_the_request(origin):
    assert allowed(origin)


@pytest.mark.parametrize(
    "origin",
    [
        "https://evil.example",
        "https://calm-river-sky.trycloudflare.com.evil.example",
        "https://evil-calm-river-sky.trycloudflare.com",
        "https://calm-river-sky.trycloudflare.com:8443",  # another port is another origin
        "null",
        "file://",
        "not a url",
        "",
    ],
)
def test_other_websites_are_refused(origin):
    assert not allowed(origin)


def test_same_origin_can_be_turned_off():
    assert not allowed("https://calm-river-sky.trycloudflare.com", same=False)


def test_missing_host_never_matches():
    assert not allowed("https://calm-river-sky.trycloudflare.com", host=None)
    assert not allowed("https://calm-river-sky.trycloudflare.com", host="")
