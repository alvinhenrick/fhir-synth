"""Tests that MCP tools expose the new seed/cache/validate params (Task 7)."""

import inspect

from fhir_synth.mcp import server


def test_generate_tool_exposes_seed_and_cache():
    params = inspect.signature(server.generate_fhir_data).parameters
    assert "seed" in params
    assert "cache" in params


def test_validate_tool_exposes_validate_flag():
    params = inspect.signature(server.validate_fhir_bundle).parameters
    assert "validate" in params
