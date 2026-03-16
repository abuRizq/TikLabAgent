"""Smoke test to verify Phase 1 setup."""


def test_import_tiklab_agent() -> None:
    """Verify tiklab_agent package can be imported."""
    import tiklab_agent  # noqa: F401

    assert tiklab_agent.__name__ == "tiklab_agent"
