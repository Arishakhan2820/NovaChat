"""Follow-up detection and retrieval-query building (no extra LLM call: on a CPU an extra
"rewrite the question" call would double the waiting time).

A question like "How long do they last?" cannot be searched on its own. When the standalone
search finds nothing AND the question looks like a follow-up, we search again using the
previous questions of the same chat as extra context.
"""

import re
from collections.abc import Sequence

_REFERENTIAL = re.compile(
    r"\b(?:it|its|they|them|their|theirs|this|that|these|those|he|him|his|she|her|hers"
    r"|former|latter|same|above|previous|earlier)\b",
    re.IGNORECASE,
)
_OPENERS = re.compile(r"^\s*(?:and|also|but|then|what about|how about)\b", re.IGNORECASE)
_MAX_FOLLOWUP_WORDS = 20  # long questions are almost always self-contained


def looks_like_followup(question: str) -> bool:
    """English-only heuristic: short question with a pronoun/demonstrative or an 'and/also...' opener."""
    if len(question.split()) > _MAX_FOLLOWUP_WORDS:
        return False
    return bool(_REFERENTIAL.search(question) or _OPENERS.match(question))


def build_retrieval_query(
    question: str, previous_questions: Sequence[str], *, max_previous: int, max_chars: int = 600
) -> str:
    """Previous user questions (oldest first) + the current one. Truncated from the FRONT so the
    current question is always kept intact."""
    previous = [q.strip() for q in previous_questions if q.strip()]
    previous = previous[-max_previous:] if max_previous > 0 else []
    return " ".join([*previous, question])[-max_chars:]
