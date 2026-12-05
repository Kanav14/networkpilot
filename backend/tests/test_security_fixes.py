from app.hiring.boards import parse_careers_url
from app.routers.contact_detail import _valid_email


def test_lookalike_hosts_are_rejected():
    assert parse_careers_url("https://evilgreenhouse.io/acme") is None
    assert parse_careers_url("https://boards.greenhouse.io/acme") == ("greenhouse", "acme")


def test_email_check_is_correct_and_fast():
    assert _valid_email("a@b.co")
    for bad in ("a@b", "a b@c.de", "@b.co", "a@@b.co"):
        assert not _valid_email(bad)
    assert _valid_email("a" * 50000 + "@" + "b" * 50000) is False
