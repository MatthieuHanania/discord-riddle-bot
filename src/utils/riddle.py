"""Riddle type constants and display formatting helpers."""

from __future__ import annotations

RIDDLE_TYPE_CLASSIC = "classic"
RIDDLE_TYPE_DOUBLE_DEF = "double_definition"
VALID_RIDDLE_TYPES = (RIDDLE_TYPE_CLASSIC, RIDDLE_TYPE_DOUBLE_DEF)


def format_answer_enumeration(answer: str) -> str:
    """Formats the letter count of an answer as a cryptic-crossword enumeration.

    Examples:
        "kayak" -> "(5)"
        "petit ami" -> "(5, 3)"
        "le petit prince" -> "(2, 5, 6)"
        "été" -> "(3)"
        "l'eau" -> "(4)"
        "arc-en-ciel" -> "(3-2-4)"
        "" -> ""
    """
    cleaned = str(answer).strip()
    if not cleaned:
        return ""

    word_counts: list[str] = []
    for token in cleaned.split():
        hyphen_counts = [
            str(sum(1 for ch in part if ch.isalnum()))
            for part in token.split("-")
        ]
        non_zero_parts = [count for count in hyphen_counts if count != "0"]
        if non_zero_parts:
            word_counts.append("-".join(non_zero_parts))

    if not word_counts:
        return ""

    return f"({', '.join(word_counts)})"


def format_riddle_display(riddle_text: str, riddle_answer: str) -> str:
    """Formats a riddle text with its answer letter-count enumeration."""
    text = str(riddle_text).strip()
    enumeration = format_answer_enumeration(riddle_answer)
    if enumeration:
        return f'"{text}" {enumeration}'
    return f'"{text}"'
