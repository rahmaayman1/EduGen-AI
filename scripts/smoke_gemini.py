from pydantic import BaseModel

from app.core.config import get_settings
from app.generation.gemini_client import build_llm_client


class Answer(BaseModel):
    capital: str


def main() -> None:
    client = build_llm_client(get_settings())
    result = client.generate_structured("What is the capital of Egypt?", Answer)
    print(result)


if __name__ == "__main__":
    main()
