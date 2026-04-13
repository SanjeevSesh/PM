import os
import json
from typing import Any

from openai import OpenAI

from .models import AIChatResponse, Board, ChatTurn

DEFAULT_OPENAI_MODEL = "gpt-4.1-mini"
CHAT_OUTPUT_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "assistant_message": {"type": "string"},
        "updated_board": {
            "anyOf": [
                {"type": "null"},
                {
                    "type": "object",
                    "additionalProperties": False,
                    "properties": {
                        "columns": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "id": {"type": "string"},
                                    "title": {"type": "string"},
                                    "cardIds": {
                                        "type": "array",
                                        "items": {"type": "string"},
                                    },
                                },
                                "required": ["id", "title", "cardIds"],
                            },
                        },
                        "cards": {
                            "type": "object",
                            "additionalProperties": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    "id": {"type": "string"},
                                    "title": {"type": "string"},
                                    "details": {"type": "string"},
                                },
                                "required": ["id", "title", "details"],
                            },
                        },
                    },
                    "required": ["columns", "cards"],
                },
            ]
        },
    },
    "required": ["assistant_message", "updated_board"],
}


def get_openai_api_key() -> str:
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured")
    return api_key


def get_openai_model() -> str:
    return os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL).strip() or DEFAULT_OPENAI_MODEL


def create_openai_client(api_key: str) -> OpenAI:
    return OpenAI(api_key=api_key)


def run_ping_prompt(client: OpenAI, model: str, prompt: str = "2+2") -> str:
    response = client.chat.completions.create(
        model=model,
        messages=[{"role": "user", "content": prompt}],
    )
    return response.choices[0].message.content or "No text returned"


def run_structured_chat_prompt(
    client: OpenAI,
    model: str,
    board: Board,
    history: list[ChatTurn],
    message: str,
) -> str:
    system_prompt = (
        "You are a Kanban assistant. Use the board, history, and user message. "
        "Return JSON only with 'assistant_message' and 'updated_board' fields. "
        "If no board change is needed, set updated_board to null."
    )
    
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "system", "content": f"Current board state: {json.dumps(board.model_dump())}"},
    ]
    
    for turn in history:
        messages.append({"role": turn.role, "content": turn.content})
    
    messages.append({"role": "user", "content": message})
    
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "kanban_chat_response",
                "strict": False,
                "schema": CHAT_OUTPUT_SCHEMA,
            }
        },
    )
    return response.choices[0].message.content or "{}"


def parse_structured_chat_output(output_text: str) -> AIChatResponse:
    try:
        payload = json.loads(output_text)
    except json.JSONDecodeError as error:
        raise RuntimeError("Structured output was not valid JSON") from error
    try:
        return AIChatResponse.model_validate(payload)
    except Exception as error:
        raise RuntimeError(f"Structured output validation failed: {error}") from error
