from typing import Any

import pytest

from app.core.exceptions import LLMResponseError, LLMUnavailableError
from app.documents.chunking import Chunk
from app.generation.schemas import GeneratedQuestion, QuestionBatch, QuestionType
from app.generation.service import (
    GenerationRequest,
    distribute_question_counts,
    generate_questions,
)
from tests.generation.fakes import FakeLLMClient

REQUEST_TWO = GenerationRequest(total_questions=2, question_types=(QuestionType.MCQ,))


def make_question() -> GeneratedQuestion:
    data: dict[str, Any] = {
        "question_type": "mcq",
        "difficulty": "easy",
        "text": "What is the capital of Egypt?",
        "options": ["Cairo", "Alexandria", "Luxor"],
        "correct_option_index": 0,
        "explanation": "Cairo is the capital.",
        "source_quote": "Cairo is the capital of Egypt.",
    }
    return GeneratedQuestion(**data)


def make_batch(size: int = 1) -> QuestionBatch:
    return QuestionBatch(questions=[make_question() for _ in range(size)])


def make_chunks() -> list[Chunk]:
    return [
        Chunk(index=0, text="first chunk", page_start=1, page_end=2),
        Chunk(index=1, text="second chunk", page_start=3, page_end=4),
    ]


@pytest.mark.parametrize(
    "total, chunk_count, expected",
    [
        (10, 3, [4, 3, 3]),
        (2, 3, [1, 1, 0]),
        (0, 3, [0, 0, 0]),
        (5, 0, []),
    ],
)
def test_distribute_question_counts(
    total: int, chunk_count: int, expected: list[int]
) -> None:
    assert distribute_question_counts(total, chunk_count) == expected


def test_questions_are_linked_to_their_source_chunk() -> None:
    client = FakeLLMClient([make_batch(), make_batch()])

    result = generate_questions(make_chunks(), client, REQUEST_TWO)

    assert [q.chunk_index for q in result.questions] == [0, 1]
    assert (result.questions[1].page_start, result.questions[1].page_end) == (3, 4)
    assert result.failed_chunk_indexes == []


def test_invalid_response_is_retried_once() -> None:
    client = FakeLLMClient([LLMResponseError("bad"), make_batch(), make_batch()])

    result = generate_questions(make_chunks(), client, REQUEST_TWO)

    assert len(result.questions) == 2
    assert len(client.prompts) == 3


def test_chunk_failing_all_attempts_is_recorded_and_others_continue() -> None:
    client = FakeLLMClient(
        [LLMResponseError("bad"), LLMResponseError("bad"), make_batch()]
    )

    result = generate_questions(make_chunks(), client, REQUEST_TWO)

    assert result.failed_chunk_indexes == [0]
    assert [q.chunk_index for q in result.questions] == [1]


def test_unavailable_error_is_not_swallowed() -> None:
    client = FakeLLMClient([LLMUnavailableError("down")])

    with pytest.raises(LLMUnavailableError):
        generate_questions(make_chunks(), client, REQUEST_TWO)


def test_extra_questions_are_trimmed_to_requested_count() -> None:
    client = FakeLLMClient([make_batch(size=3)])
    request = GenerationRequest(total_questions=1, question_types=(QuestionType.MCQ,))

    result = generate_questions(make_chunks()[:1], client, request)

    assert len(result.questions) == 1


def test_chunks_with_zero_quota_are_not_sent_to_the_llm() -> None:
    client = FakeLLMClient([make_batch()])
    request = GenerationRequest(total_questions=1, question_types=(QuestionType.MCQ,))

    generate_questions(make_chunks(), client, request)

    assert len(client.prompts) == 1
