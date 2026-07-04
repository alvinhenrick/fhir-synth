"""Tests for one-step-install packaging files (Task 6)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_marketplace_json_valid():
    data = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text())
    assert data["plugins"], "marketplace must list at least one plugin"


def test_plugin_json_valid_and_names_plugin():
    data = json.loads((ROOT / "plugins/fhir-synth/.claude-plugin/plugin.json").read_text())
    assert data["name"] == "fhir-synth"


def test_mcp_json_points_at_server():
    data = json.loads((ROOT / "plugins/fhir-synth/.mcp.json").read_text())
    assert data["mcpServers"]["fhir-synth"]["command"] == "fhir-synth-mcp"
