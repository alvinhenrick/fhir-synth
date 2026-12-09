"""Clinical-domain skills: agentskills.io SKILL.md folders (built-in + user dirs).

The host model (or `fhir-synth generate`) picks skills by their `description`;
fhir-synth only discovers and serves them.
"""

from fhir_synth.skills.loader import Skill, SkillLoader

__all__ = ["Skill", "SkillLoader"]
