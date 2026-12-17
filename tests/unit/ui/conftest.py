import pytest


@pytest.fixture(autouse=True)
def mock_ui_argos_available(monkeypatch):
    """Ensure UI tests default to having translation models available so UI actions are testable in headless CI."""
    from readgoblin.translation.argos_translator import ArgosTranslator

    monkeypatch.setattr(ArgosTranslator, "is_available", lambda self: True)
