from {{package}}.core import health


def test_health() -> None:
    assert health() == "ok"
