"""
AI quiz generation service for Mixed Quiz mode.

Primary path:
    - generate questions with Gemini
Validation:
    - strict schema checks and cleanup
Fallback:
    - deterministic local generation when AI is unavailable
"""

from __future__ import annotations

import json
import random
import re
from dataclasses import dataclass

from config import settings
from models import Card
from services.ai_text import _call_gemini

SUPPORTED_QUESTION_TYPES = [
    "mcq_meaning",
    "mcq_usage",
    "cloze_phrase",
    "typed_phrase",
    "typed_meaning",
]


@dataclass
class GeneratedQuizQuestion:
    card_id: int
    question_type: str
    prompt: str
    options: list[str]
    correct_answer: str
    accepted_answers: list[str]
    feedback: str
    difficulty: int = 3
    points: int = 1


def _extract_json_block(text: str) -> str:
    text = text.strip()
    if text.startswith("{") and text.endswith("}"):
        return text

    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    raise ValueError("No JSON object found in AI response.")


def _contains_polish_chars(value: str) -> bool:
    return bool(re.search(r"[ąćęłńóśźżĄĆĘŁŃÓŚŹŻ]", value))


def _normalize_space(text: str) -> str:
    return " ".join((text or "").split()).strip()


def _make_unique_options(
    correct: str, distractors: list[str], rng: random.Random
) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []

    for option in [correct, *distractors]:
        cleaned = _normalize_space(option)
        if not cleaned:
            continue
        key = cleaned.lower()
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
        if len(result) >= 4:
            break

    while len(result) < 4:
        filler = f"Option {len(result) + 1}"
        if filler.lower() not in seen:
            seen.add(filler.lower())
            result.append(filler)

    rng.shuffle(result)
    if correct not in result:
        result[-1] = correct
        rng.shuffle(result)
    return result


def _fallback_question_for_card(
    card: Card,
    all_cards: list[Card],
    question_type: str,
    rng: random.Random,
) -> GeneratedQuizQuestion:
    phrase = _normalize_space(card.phrase)
    explanation = _normalize_space(card.explanation)
    example = _normalize_space(card.example_sentence)

    if question_type == "mcq_usage":
        distractor_examples = [
            _normalize_space(c.example_sentence)
            for c in all_cards
            if c.id != card.id and c.example_sentence
        ]
        options = _make_unique_options(
            example,
            distractor_examples,
            rng,
        )
        return GeneratedQuizQuestion(
            card_id=card.id,
            question_type=question_type,
            prompt=f"Choose the sentence that best uses the phrase '{phrase}'.",
            options=options,
            correct_answer=example,
            accepted_answers=[example],
            feedback="Review how the phrase fits into natural context.",
            difficulty=3,
        )

    if question_type == "cloze_phrase":
        lower_example = example.lower()
        lower_phrase = phrase.lower()
        if lower_phrase in lower_example:
            idx = lower_example.index(lower_phrase)
            cloze = example[:idx] + "____" + example[idx + len(phrase) :]
        else:
            cloze = f"Complete with the correct phrase: ____"
        return GeneratedQuizQuestion(
            card_id=card.id,
            question_type=question_type,
            prompt=f"Fill in the blank with the best phrase:\n{cloze}",
            options=[],
            correct_answer=phrase,
            accepted_answers=[phrase],
            feedback="Exact phrase form matters in cloze questions.",
            difficulty=4,
        )

    if question_type == "typed_phrase":
        return GeneratedQuizQuestion(
            card_id=card.id,
            question_type=question_type,
            prompt=(
                "Type the exact English phrase that matches this meaning:\n"
                f"{explanation}"
            ),
            options=[],
            correct_answer=phrase,
            accepted_answers=[phrase],
            feedback="Try to recall the phrase exactly, including article/preposition.",
            difficulty=4,
        )

    if question_type == "typed_meaning":
        return GeneratedQuizQuestion(
            card_id=card.id,
            question_type=question_type,
            prompt=(
                f"In your own words, what does the phrase '{phrase}' mean? "
                "Keep it short."
            ),
            options=[],
            correct_answer=explanation,
            accepted_answers=[explanation],
            feedback="A concise core meaning is enough.",
            difficulty=3,
        )

    # Default: mcq_meaning
    distractor_meanings = [
        _normalize_space(c.explanation)
        for c in all_cards
        if c.id != card.id and c.explanation
    ]
    options = _make_unique_options(explanation, distractor_meanings, rng)
    return GeneratedQuizQuestion(
        card_id=card.id,
        question_type="mcq_meaning",
        prompt=f"What is the best meaning of the phrase '{phrase}'?",
        options=options,
        correct_answer=explanation,
        accepted_answers=[explanation],
        feedback="Compare subtle meaning differences, not just keywords.",
        difficulty=3,
    )


def _local_fallback_questions(
    cards: list[Card], question_count: int
) -> list[GeneratedQuizQuestion]:
    rng = random.Random(42)
    if not cards:
        return []

    card_pool = sorted(
        cards,
        key=lambda c: (
            -(c.times_incorrect or 0),
            c.leitner_box,
            c.id,
        ),
    )

    generated: list[GeneratedQuizQuestion] = []
    for i in range(question_count):
        card = card_pool[i % len(card_pool)]
        q_type = SUPPORTED_QUESTION_TYPES[i % len(SUPPORTED_QUESTION_TYPES)]
        generated.append(_fallback_question_for_card(card, cards, q_type, rng))

    return generated


def _validate_ai_question(
    item: dict,
    card_lookup: dict[int, Card],
) -> GeneratedQuizQuestion | None:
    try:
        card_id = int(item.get("card_id"))
    except Exception:
        return None
    if card_id not in card_lookup:
        return None

    question_type = _normalize_space(item.get("question_type", ""))
    if question_type not in SUPPORTED_QUESTION_TYPES:
        return None

    prompt = _normalize_space(item.get("prompt", ""))
    correct_answer = _normalize_space(item.get("correct_answer", ""))
    if not prompt or not correct_answer:
        return None

    options = item.get("options", [])
    if not isinstance(options, list):
        options = []
    options = [_normalize_space(str(o)) for o in options if _normalize_space(str(o))]

    accepted = item.get("accepted_answers", [])
    if not isinstance(accepted, list):
        accepted = []
    accepted_answers = [
        _normalize_space(str(a)) for a in accepted if _normalize_space(str(a))
    ]
    if not accepted_answers:
        accepted_answers = [correct_answer]
    elif correct_answer not in accepted_answers:
        accepted_answers.insert(0, correct_answer)

    if question_type.startswith("mcq"):
        unique = list(dict.fromkeys(options))
        if len(unique) < 4:
            return None
        options = unique[:4]
        if correct_answer not in options:
            return None
    else:
        options = []

    feedback = _normalize_space(item.get("feedback", ""))
    if not feedback:
        feedback = "Review this card and repeat it once more."

    difficulty = item.get("difficulty", 3)
    try:
        difficulty = max(1, min(5, int(difficulty)))
    except Exception:
        difficulty = 3

    # Questions must stay in English.
    values_to_check = [prompt, correct_answer, feedback, *options]
    if any(_contains_polish_chars(v) for v in values_to_check):
        return None

    return GeneratedQuizQuestion(
        card_id=card_id,
        question_type=question_type,
        prompt=prompt,
        options=options,
        correct_answer=correct_answer,
        accepted_answers=accepted_answers,
        feedback=feedback,
        difficulty=difficulty,
        points=1,
    )


async def generate_mixed_quiz_questions(
    cards: list[Card], question_count: int
) -> list[GeneratedQuizQuestion]:
    """
    Generate Mixed Quiz questions for a set.

    Uses AI first and falls back to deterministic local generation when
    AI is unavailable or returns invalid payload.
    """
    if not cards or question_count <= 0:
        return []

    if not settings.GEMINI_API_KEY:
        return _local_fallback_questions(cards, question_count)

    card_lookup = {card.id: card for card in cards}
    card_payload = [
        {
            "card_id": card.id,
            "phrase": card.phrase,
            "explanation": card.explanation,
            "example_sentence": card.example_sentence,
            "leitner_box": card.leitner_box,
            "times_correct": card.times_correct,
            "times_incorrect": card.times_incorrect,
        }
        for card in cards
    ]

    system_msg = (
        "You are an expert English learning quiz designer. "
        "All output must be in English. Return strict JSON only."
    )
    prompt = (
        "Generate a challenging Mixed Quiz from the provided cards.\n"
        f"Create exactly {question_count} questions.\n"
        "Allowed question_type values:\n"
        "- mcq_meaning\n"
        "- mcq_usage\n"
        "- cloze_phrase\n"
        "- typed_phrase\n"
        "- typed_meaning\n"
        "Rules:\n"
        "1) Keep prompts and feedback in English only.\n"
        "2) For mcq_* provide exactly 4 options and make distractors plausible.\n"
        "3) correct_answer must be one of options for mcq_*.\n"
        "4) accepted_answers should include short variants for typed questions.\n"
        "5) Use card_id from input, do not invent IDs.\n"
        "6) difficulty is integer 1..5.\n\n"
        "Return JSON in this exact format:\n"
        "{\n"
        '  "questions": [\n'
        "    {\n"
        '      "card_id": 1,\n'
        '      "question_type": "mcq_meaning",\n'
        '      "prompt": "...",\n'
        '      "options": ["...", "...", "...", "..."],\n'
        '      "correct_answer": "...",\n'
        '      "accepted_answers": ["..."],\n'
        '      "feedback": "...",\n'
        '      "difficulty": 3\n'
        "    }\n"
        "  ]\n"
        "}\n\n"
        f"Cards:\n{json.dumps(card_payload, ensure_ascii=True)}"
    )

    try:
        raw = await _call_gemini(prompt=prompt, system_msg=system_msg)
        block = _extract_json_block(raw)
        data = json.loads(block)
        raw_questions = data.get("questions", [])
        if not isinstance(raw_questions, list):
            raise ValueError("questions is not a list")

        parsed: list[GeneratedQuizQuestion] = []
        for item in raw_questions:
            if not isinstance(item, dict):
                continue
            question = _validate_ai_question(item, card_lookup)
            if question:
                parsed.append(question)

        if len(parsed) < question_count:
            raise ValueError("AI returned insufficient valid questions")
        return parsed[:question_count]
    except Exception:
        return _local_fallback_questions(cards, question_count)

