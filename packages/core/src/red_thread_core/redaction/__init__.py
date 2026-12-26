"""Secret redaction, built on the detect-secrets detectors and applied to every free-text field."""

from red_thread_core.redaction.hits import Hit, Redaction, grow_inside, trim_edges
from red_thread_core.redaction.markers import compile_redacted
from red_thread_core.redaction.patterns import SecretPatterns, create_secret_patterns

__all__ = [
    'Hit',
    'Redaction',
    'SecretPatterns',
    'compile_redacted',
    'create_secret_patterns',
    'grow_inside',
    'trim_edges',
]
