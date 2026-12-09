"""Tests for skill discovery and parsing."""

import textwrap
from pathlib import Path

from fhir_synth.skills.loader import SkillLoader, _parse_skill_md

# ── Fixtures ────────────────────────────────────────────────────────────

# Per the agentskills.io spec, `description` is the selection signal.
# Sample frontmatter mirrors that — no `keywords:` field.

SAMPLE_SKILL_MD = textwrap.dedent("""\
    ---
    name: test-skill
    description: A test skill for unit testing. Use when user mentions testing or pytest.
    resource_types: [Patient, Observation]
    always: false
    ---

    # Test Skill

    This is the body of the test skill.
    - Rule 1
    - Rule 2
""")

ALWAYS_SKILL_MD = textwrap.dedent("""\
    ---
    name: always-on
    description: Always included skill for patient demographics.
    resource_types: [Patient]
    always: true
    ---

    Always-on body content.
""")

MINIMAL_SKILL_MD = textwrap.dedent("""\
    ---
    name: minimal
    description: Minimal skill with only required fields.
    ---

    Minimal body.
""")

# Legacy file with `keywords:` — confirms backward-compat (loader ignores it).
LEGACY_KEYWORDS_SKILL_MD = textwrap.dedent("""\
    ---
    name: legacy-keywords
    description: Legacy skill that still declares a keywords field.
    keywords: [legacy, ignored, deprecated]
    resource_types: [Patient]
    ---

    Legacy body.
""")


# ── _parse_skill_md ────────────────────────────────────────────────────


def test_parse_full_skill() -> None:
    skill = _parse_skill_md(SAMPLE_SKILL_MD, "/fake/SKILL.md")
    assert skill is not None
    assert skill.name == "test-skill"
    assert "unit testing" in skill.description
    assert skill.resource_types == ["Patient", "Observation"]
    assert skill.always is False
    assert "Rule 1" in skill.body


def test_parse_minimal_skill() -> None:
    skill = _parse_skill_md(MINIMAL_SKILL_MD, "/fake/SKILL.md")
    assert skill is not None
    assert skill.name == "minimal"
    assert skill.resource_types == []
    assert skill.always is False


def test_parse_always_on_skill() -> None:
    skill = _parse_skill_md(ALWAYS_SKILL_MD, "/fake/SKILL.md")
    assert skill is not None
    assert skill.always is True


def test_parse_legacy_keywords_field_is_ignored() -> None:
    """SKILL.md files with legacy `keywords:` should still parse cleanly."""
    skill = _parse_skill_md(LEGACY_KEYWORDS_SKILL_MD, "/fake/SKILL.md")
    assert skill is not None
    assert skill.name == "legacy-keywords"
    assert not hasattr(skill, "keywords")


def test_parse_no_frontmatter() -> None:
    result = _parse_skill_md("# Just markdown\nNo frontmatter here.", "/fake/SKILL.md")
    assert result is None


def test_parse_missing_name() -> None:
    content = "---\ndescription: No name field\n---\nBody."
    result = _parse_skill_md(content, "/fake/SKILL.md")
    assert result is None


def test_parse_missing_description() -> None:
    content = "---\nname: no-desc\n---\nBody."
    result = _parse_skill_md(content, "/fake/SKILL.md")
    assert result is None


def test_parse_invalid_yaml() -> None:
    content = "---\n: invalid: yaml: [[\n---\nBody."
    result = _parse_skill_md(content, "/fake/SKILL.md")
    assert result is None


def test_parse_source_label() -> None:
    skill = _parse_skill_md(SAMPLE_SKILL_MD, "/fake/SKILL.md", source="user")
    assert skill is not None
    assert skill.source == "user"


# ── SkillLoader (filesystem discovery) ──────────────────────────────────


class TestSkillLoader:
    """Tests for skill discovery from directories."""

    def test_discover_from_user_dir(self, tmp_path: Path) -> None:
        """Create a skill in a temp dir and verify discovery."""
        skill_dir = tmp_path / "my-skill"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL_MD)

        loader = SkillLoader(user_dirs=[tmp_path])
        skills = loader.discover()
        user_skills = [s for s in skills if s.source == "user"]
        assert any(s.name == "test-skill" for s in user_skills)

    def test_discover_empty_dir(self, tmp_path: Path) -> None:
        """Empty directory should not crash."""
        loader = SkillLoader(user_dirs=[tmp_path])
        skills = loader.discover()
        assert isinstance(skills, list)

    def test_discover_nonexistent_dir(self) -> None:
        """Non-existent directory should not crash."""
        loader = SkillLoader(user_dirs=[Path("/nonexistent/path")])
        skills = loader.discover()
        assert isinstance(skills, list)

    def test_user_overrides_builtin(self, tmp_path: Path) -> None:
        """User skill with same name as built-in should override it."""
        skill_dir = tmp_path / "patient-variation"
        skill_dir.mkdir()
        (skill_dir / "SKILL.md").write_text(
            textwrap.dedent("""\
            ---
            name: patient-variation
            description: User override for patient variation.
            resource_types: [Patient]
            always: true
            ---

            User-provided patient variation body.
        """)
        )

        loader = SkillLoader(user_dirs=[tmp_path])
        skills = loader.discover()
        pv = [s for s in skills if s.name == "patient-variation"]
        assert len(pv) == 1
        assert pv[0].source == "user"
        assert "User-provided" in pv[0].body

    def test_discover_caches(self, tmp_path: Path) -> None:
        """Repeated discover() calls should return cached results."""
        loader = SkillLoader(user_dirs=[tmp_path])
        result1 = loader.discover()
        result2 = loader.discover()
        assert result1 is result2

    def test_reset_clears_cache(self, tmp_path: Path) -> None:
        """reset() should force re-discovery."""
        loader = SkillLoader(user_dirs=[tmp_path])
        result1 = loader.discover()
        loader.reset()
        result2 = loader.discover()
        assert result1 is not result2


# ── Built-in skills discovery ────────────────────────────────────────


class TestBuiltinSkills:
    """Verify that the built-in skills ship correctly."""

    def test_builtin_skills_exist(self) -> None:
        loader = SkillLoader()
        skills = loader.discover()
        assert len(skills) >= 11

    def test_builtin_skills_have_bodies(self) -> None:
        loader = SkillLoader()
        skills = loader.discover()
        for skill in skills:
            assert skill.body, f"Skill {skill.name} has empty body"
            assert skill.description, f"Skill {skill.name} has empty description"

    def test_always_on_skills_exist(self) -> None:
        loader = SkillLoader()
        skills = loader.discover()
        always_on = [s for s in skills if s.always]
        assert {s.name for s in always_on} == {"fhir-synth", "patient-variation"}

    def test_all_builtin_are_builtin_source(self) -> None:
        loader = SkillLoader()
        skills = loader.discover()
        for skill in skills:
            assert skill.source == "builtin"
