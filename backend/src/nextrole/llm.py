"""LLM access: the OpenRouter chat model and the structured call with retry and fallback."""
from langchain_core.runnables import RunnableConfig
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from nextrole import config
from nextrole.monitoring import with_step
from nextrole.resilience import call_with_fallback
from nextrole.runtime import current_model, get_api_key


def get_llm(model: str | None = None) -> ChatOpenAI:
    """LLM via OpenRouter: given model, else the model chosen in this session, else the default."""
    model = model or current_model()
    # OpenRouter reasoning parameter: low effort for faster answers (only where it helps)
    extra_body = {"reasoning": {"effort": "low"}} if model in config.REASONING_LOW_MODELS else None
    # No temperature set: some models (e.g. gpt-5-mini) only accept the default
    return ChatOpenAI(
        model=model,
        base_url=config.OPENROUTER_BASE_URL,
        api_key=get_api_key(),
        extra_body=extra_body,
        max_retries=0,  # retries and the fallback model are handled (and logged) in resilience.py
    )


def invoke_structured[T: BaseModel](schema: type[T], messages: list, run_config: RunnableConfig | None, step: str) -> T:
    """Structured LLM call with one retry and the fallback model (resilience.call_with_fallback)."""
    return call_with_fallback(
        lambda model: get_llm(model).with_structured_output(schema).invoke(
            messages, config=with_step(run_config, step)
        ),
        step,
    )
