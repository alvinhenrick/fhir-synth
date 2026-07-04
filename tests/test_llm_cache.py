"""Tests for opt-in LLM disk cache and seed passthrough (Task 1)."""

from unittest.mock import MagicMock, patch

from fhir_synth.llm import LLMProvider


def _fake_response(text: str):
    resp = MagicMock()
    resp.choices = [MagicMock()]
    resp.choices[0].message.content = text
    return resp


def test_seed_is_forwarded_to_completion():
    provider = LLMProvider(model="gpt-4", seed=42)
    with patch("litellm.completion", return_value=_fake_response("ok")) as comp:
        provider.generate_text("hello")
    assert comp.call_args.kwargs["seed"] == 42


def test_cache_disabled_by_default():
    provider = LLMProvider(model="gpt-4")
    with patch("litellm.completion", return_value=_fake_response("ok")) as comp:
        provider.generate_text("hello")
    assert comp.call_args.kwargs.get("caching") is not True


def test_cache_enabled_sets_caching_flag():
    provider = LLMProvider(model="gpt-4", cache=True)
    with patch("litellm.completion", return_value=_fake_response("ok")) as comp:
        provider.generate_text("hello")
    assert comp.call_args.kwargs["caching"] is True
