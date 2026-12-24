"""LLM_REASONING_EFFORT policy: a non-empty env value is forced for every chat turn (the client's choice is ignored and
`/chat/runtime-settings` reports it so the UI hides the control); empty leaves the choice to the user."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.features.chat import service


def test_env_value_overrides_whatever_the_client_asked_for(monkeypatch):
    monkeypatch.setattr(service.settings, "llm_reasoning_effort", "low")
    assert service.effective_reasoning_effort("max") == "low"
    assert service.effective_reasoning_effort(None) == "low"


def test_empty_env_uses_the_users_choice_or_sends_nothing(monkeypatch):
    monkeypatch.setattr(service.settings, "llm_reasoning_effort", "")
    assert service.effective_reasoning_effort("high") == "high"
    assert service.effective_reasoning_effort("none") == "none"  # "none" is a real choice, not "unset"
    assert service.effective_reasoning_effort(None) is None
    assert service.effective_reasoning_effort("") is None


def test_env_value_is_normalised_and_validated():
    assert Settings(llm_reasoning_effort=" HIGH ").llm_reasoning_effort == "high"
    assert Settings(llm_reasoning_effort="").llm_reasoning_effort == ""
    with pytest.raises(ValidationError):
        Settings(llm_reasoning_effort="turbo")
