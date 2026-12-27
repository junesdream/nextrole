"""Model and own OpenRouter key of one request (the web app's counterpart of the Streamlit sidebar).

The browser sends both as headers with each paid request. The key lives only in this request's
context: it is never stored, logged or repeated in a response.
"""
import re
from dataclasses import dataclass, field
from typing import Annotated

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from nextrole import config

MODEL_HEADER = "X-NextRole-Model"
KEY_HEADER = "X-OpenRouter-Key"
# Visible ASCII without spaces; the same rule as in frontend/src/lib/ai-store.ts
_KEY_FORMAT = re.compile(r"[!-~]{8,200}")
BAD_KEY = "The API key has an invalid format."
BAD_MODEL = "Unsupported model."
REFUSED = (
    "The AI provider refused the request. Check your OpenRouter key; "
    "without your own key, the server's API access must be checked."
)

router = APIRouter(tags=["ai settings"])


@dataclass(frozen=True)
class AiChoice:
    model: str | None = None  # None: config.LLM_MODEL
    api_key: str | None = field(default=None, repr=False)  # None: the server's key


class Model(BaseModel):
    id: str
    label: str


class Models(BaseModel):
    models: list[Model]
    default: str


def ai_choice(
    model: Annotated[str | None, Header(alias=MODEL_HEADER)] = None,
    api_key: Annotated[str | None, Header(alias=KEY_HEADER)] = None,
) -> AiChoice:
    """Checked headers. The error messages never repeat the value."""
    if model and model not in config.AVAILABLE_MODELS.values():
        raise HTTPException(400, BAD_MODEL)
    if api_key and not _KEY_FORMAT.fullmatch(api_key):
        raise HTTPException(400, BAD_KEY)
    return AiChoice(model=model or None, api_key=api_key or None)


@router.get("/models")
def models() -> Models:
    """The models of the Streamlit sidebar."""
    return Models(
        models=[Model(id=model_id, label=label) for label, model_id in config.AVAILABLE_MODELS.items()],
        default=config.LLM_MODEL,
    )
