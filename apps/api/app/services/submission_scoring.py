from __future__ import annotations

from difflib import SequenceMatcher
import re
from typing import Literal

from app.models import ExercisePack


ScoreBand = Literal["needs_support", "developing", "proficient"]


def tokenize_answer_text(text: str) -> set[str]:
    lowered = text.lower()
    chunks = re.findall(r"[\u4e00-\u9fff]+|[a-z0-9_]+", lowered)
    tokens: set[str] = set()
    for chunk in chunks:
        if re.fullmatch(r"[\u4e00-\u9fff]+", chunk):
            tokens.update(chunk)
            if len(chunk) > 1:
                tokens.update(chunk[index : index + 2] for index in range(len(chunk) - 1))
            if len(chunk) > 2:
                tokens.update(chunk[index : index + 3] for index in range(len(chunk) - 2))
        else:
            tokens.add(chunk)
    return {token for token in tokens if token.strip()}


def normalize_text(text: str) -> str:
    return re.sub(r"[\s，。！？；：、,.!?;:'\"“”‘’（）()\-]+", "", text).lower()


def score_text_answer(answer: str, expected: str) -> float:
    if not answer.strip():
        return 0.0

    normalized_answer = normalize_text(answer)
    normalized_expected = normalize_text(expected)
    if normalized_answer and normalized_answer == normalized_expected:
        return 1.0

    answer_terms = tokenize_answer_text(answer)
    expected_terms = tokenize_answer_text(expected)
    if not expected_terms:
        return 0.6

    overlap = len(answer_terms & expected_terms)
    recall = overlap / max(len(expected_terms), 1)
    precision = overlap / max(len(answer_terms), 1)
    lexical_score = recall * 0.7 + precision * 0.3
    similarity_bonus = SequenceMatcher(None, normalized_answer, normalized_expected).ratio() * 0.2

    if overlap == 0 and similarity_bonus < 0.05:
        return 0.1

    return min(1.0, round(max(0.15, lexical_score + similarity_bonus), 2))


def score_band_for_average(average_score: float) -> ScoreBand:
    if average_score >= 0.68:
        return "proficient"
    if average_score >= 0.32:
        return "developing"
    return "needs_support"


def fallback_submission_assessment(exercise: ExercisePack, answers: dict[str, str]) -> tuple[float, ScoreBand]:
    total_score = 0.0
    for question, expected_answer in zip(exercise.questions, exercise.reference_answers, strict=True):
        answer = answers.get(question.id, "")
        total_score += score_text_answer(answer, expected_answer)

    average_score = round(total_score / max(len(exercise.questions), 1), 2)
    return average_score, score_band_for_average(average_score)
