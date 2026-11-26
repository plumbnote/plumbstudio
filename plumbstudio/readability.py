"""Word-count, revision delta, and Flesch readability statistics (stdlib only)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Optional

_WORD_RE = re.compile(r"[A-Za-z0-9']+")
_SENTENCE_RE = re.compile(r"[.!?]+")
_VOWEL_GROUP_RE = re.compile(r"[aeiouy]+", re.IGNORECASE)


@dataclass
class ReadabilityStats:
    """Computed text and readability metrics for a draft revision."""

    words: int
    characters: int
    sentences: int
    reading_seconds: int
    flesch_score: float
    grade_label: str
    word_delta: Optional[int] = None

    def summary(self, prior_version: Optional[int] = None) -> str:
        delta_part = ""
        if self.word_delta is not None:
            sign = "+" if self.word_delta >= 0 else ""
            ref = f" vs v{prior_version}" if prior_version is not None else ""
            delta_part = f" ({sign}{self.word_delta}{ref})"
        return (
            f"{self.words} words{delta_part} · {self.sentences} sentences · "
            f"~{self.reading_seconds}s read · Readability {self.flesch_score:.0f} ({self.grade_label})"
        )


def _count_syllables(word: str) -> int:
    cleaned = re.sub(r"[^a-z]", "", word.lower())
    if not cleaned:
        return 1
    if len(cleaned) <= 3:
        return 1
    if cleaned.endswith("e") and not cleaned.endswith("le"):
        cleaned = cleaned[:-1]
    groups = _VOWEL_GROUP_RE.findall(cleaned)
    return max(1, len(groups))


def _grade_label(score: float) -> str:
    if score >= 70.0:
        return "Easy"
    if score >= 50.0:
        return "Standard"
    return "Complex"


def analyze_text(text: str, prior_text: Optional[str] = None) -> ReadabilityStats:
    """Compute word count, reading time, Flesch Reading Ease, and optional delta."""
    words_list = _WORD_RE.findall(text or "")
    word_count = len(words_list)
    char_count = len(text or "")
    if word_count == 0:
        prior_words = len(_WORD_RE.findall(prior_text)) if prior_text is not None else None
        delta = (0 - prior_words) if prior_words is not None else None
        return ReadabilityStats(
            words=0,
            characters=char_count,
            sentences=0,
            reading_seconds=0,
            flesch_score=100.0,
            grade_label="Easy",
            word_delta=delta,
        )

    sentence_splits = [s for s in _SENTENCE_RE.split(text.strip()) if s.strip()]
    sentences = max(1, len(sentence_splits))
    syllables = sum(_count_syllables(w) for w in words_list)

    # Flesch Reading Ease: 206.835 - 1.015*(words/sentences) - 84.6*(syllables/words)
    raw_score = 206.835 - 1.015 * (word_count / sentences) - 84.6 * (syllables / word_count)
    score = max(0.0, min(100.0, raw_score))
    reading_seconds = max(1, math.ceil((word_count / 200.0) * 60.0))

    word_delta = None
    if prior_text is not None:
        prior_words = len(_WORD_RE.findall(prior_text))
        word_delta = word_count - prior_words

    return ReadabilityStats(
        words=word_count,
        characters=char_count,
        sentences=sentences,
        reading_seconds=reading_seconds,
        flesch_score=score,
        grade_label=_grade_label(score),
        word_delta=word_delta,
    )
