from app.generation.prompts import PROMPT_VERSION, build_generation_prompt
from app.generation.schemas import Difficulty, QuestionType


def test_prompt_contains_chunk_text_and_requirements() -> None:
    prompt = build_generation_prompt(
        "Cairo is the capital of Egypt.",
        question_count=3,
        question_types=(QuestionType.MCQ, QuestionType.TRUE_FALSE),
        difficulty=Difficulty.HARD,
    )

    assert "Cairo is the capital of Egypt." in prompt
    assert "exactly 3 questions" in prompt
    assert "mcq, true_false" in prompt
    assert 'difficulty "hard"' in prompt


def test_prompt_mixes_difficulty_when_not_specified() -> None:
    prompt = build_generation_prompt("text", 1, (QuestionType.MCQ,), None)
    assert "Mix difficulty levels" in prompt


def test_prompt_version_is_defined() -> None:
    assert PROMPT_VERSION
