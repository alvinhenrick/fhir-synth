"""Note scoring for note cases. The logic lives in the package
(fhir_synth.validation.note_scoring) so the eval and the clinical-notes skill check in the
headless loop judge notes the same way."""

from fhir_synth.validation.note_scoring import notes

__all__ = ["notes"]
