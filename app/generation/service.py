import logging
from dataclasses import dataclass

from app.core.exceptions import LLMResponseError
from app.documents.chunking import Chunk
from app.generation.llm_client import LLMClient
from app.generation.prompts import build_generation_prompt
from app.generation.schemas import (
    Difficulty,
    GeneratedQuestion,
    QuestionBatch,
    QuestionType,
)

logger = logging.getLogger(__name__)

MAX_ATTEMPTS_PER_CHUNK = 2


@dataclass(frozen=True)
class GenerationRequest:
    total_questions: int
    question_types: tuple[QuestionType, ...]
    difficulty: Difficulty | None = None


@dataclass(frozen=True)
class SourcedQuestion:
    question: GeneratedQuestion
    chunk_index: int
    page_start: int
    page_end: int


@dataclass(frozen=True)
class GenerationResult:
    questions: list[SourcedQuestion]
    failed_chunk_indexes: list[int]


def distribute_question_counts(total: int, chunk_count: int) -> list[int]:
    """Split total questions across chunks as evenly as possible."""
    if chunk_count <= 0:
        return []
    base, remainder = divmod(total, chunk_count)
    return [base + (1 if index < remainder else 0) for index in range(chunk_count)]


def generate_questions(
    chunks: list[Chunk], client: LLMClient, request: GenerationRequest
) -> GenerationResult:
    """Generate questions for every chunk and keep track of their sources."""
    counts = distribute_question_counts(request.total_questions, len(chunks))
    questions: list[SourcedQuestion] = []
    failed_chunk_indexes: list[int] = []

    for chunk, count in zip(chunks, counts, strict=True):
        if count == 0:
            continue
        batch = _generate_for_chunk(chunk, count, client, request)
        if batch is None:
            failed_chunk_indexes.append(chunk.index)
            continue
        questions.extend(
            SourcedQuestion(
                question=question,
                chunk_index=chunk.index,
                page_start=chunk.page_start,
                page_end=chunk.page_end,
            )
            for question in batch.questions[:count]
        )

    return GenerationResult(questions, failed_chunk_indexes)


def _generate_for_chunk(
    chunk: Chunk, count: int, client: LLMClient, request: GenerationRequest
) -> QuestionBatch | None:
    prompt = build_generation_prompt(
        chunk.text, count, request.question_types, request.difficulty
    )
    for attempt in range(1, MAX_ATTEMPTS_PER_CHUNK + 1):
        try:
            return client.generate_structured(prompt, QuestionBatch)
        except LLMResponseError:
            logger.warning(
                "Invalid LLM response for chunk %d (attempt %d/%d)",
                chunk.index,
                attempt,
                MAX_ATTEMPTS_PER_CHUNK,
            )
    return None
