"""Claude-backed parser and explainer behind the agent's injectable interfaces.

The model reads the shopper's sentence and phrases the explanation; it never prices anything.
Calls go through LangChain's ChatAnthropic. The key comes from the environment or a local
.env file, which is never committed.
"""

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from bestcart.agent.explain import (
    Explainer,
    ExplainerError,
    ExplanationFacts,
    rupees,
    template_explainer,
)
from bestcart.agent.graph import ParserUnavailable, RequestParser
from bestcart.agent.state import BasketLine, ParsedRequest
from bestcart.offers.extract import BANK_ALIASES

ENV_PATH = Path(__file__).resolve().parents[3] / ".env"
DEFAULT_MODEL = "claude-haiku-5-5"
PROVIDER_VAR = "BESTCART_PROVIDER"
# provider -> (environment variable holding its key, default model); override with BESTCART_MODEL
PROVIDERS = {
    "anthropic": ("ANTHROPIC_API_KEY", DEFAULT_MODEL),
    "gemini": ("GOOGLE_API_KEY", "gemini-flash-latest"),
}

EXPLAINER_PROMPT = (
    "You explain a price comparison to a shopper in India. FACTS (JSON) come from a "
    "deterministic pricing engine and are exact. Write 2 to 4 plain sentences, no markdown "
    "and no lists.\n"
    "Name the cheapest platform and what made it cheapest (offers applied, fees waived). Say "
    "how much more the next platform costs. If a platform's offer was skipped you may say why, "
    "using the reason given.\n"
    "If FACTS has a data_note, include it word for word as your last sentence.\n"
    "Copy amounts exactly as written in FACTS, such as 'Rs 152.00'. Never add, subtract, round "
    "or convert amounts, and never state an amount that is not in FACTS. Copy platform names "
    "and offer codes exactly."
)


class LlmLine(BaseModel):
    """One product the shopper wants, as the model reports it."""

    name: str = Field(description="The product as said, without quantity or size words")
    quantity: int = Field(default=1, description="How many; 1 if not stated")
    size_label: str | None = Field(
        default=None, description="Pack size such as '750 ml', '1 L' or '52 g'; null if absent"
    )


class LlmParse(BaseModel):
    """The structure the parser model must return."""

    lines: list[LlmLine] = Field(description="Every product the shopper wants")
    bank: str | None = Field(default=None, description="Bank of the card they pay with")
    is_first_order: bool = Field(default=False, description="True only for a first order")
    memberships: list[str] = Field(
        default_factory=list, description="Apps whose paid membership they hold"
    )


def load_env_file(path: Path = ENV_PATH) -> None:
    """Load KEY=VALUE lines into os.environ without overriding variables already set."""
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        stripped = raw.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, value = stripped.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def build_llm(model: str | None = None, env_path: Path = ENV_PATH) -> Any:
    """A chat model for the configured provider, or a clear error if it is not set up."""
    load_env_file(env_path)
    provider = (os.environ.get(PROVIDER_VAR) or "anthropic").strip().casefold()
    if provider not in PROVIDERS:
        raise RuntimeError(f"unknown {PROVIDER_VAR} {provider!r}; use one of {sorted(PROVIDERS)}")
    key_var, default_model = PROVIDERS[provider]
    key = os.environ.get(key_var)
    if not key:
        raise RuntimeError(f"{key_var} is not set; copy .env.example to .env and add it")
    chosen = model or os.environ.get("BESTCART_MODEL") or default_model
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(
            model=chosen,
            temperature=0,
            max_output_tokens=700,
            timeout=60,
            max_retries=2,
            google_api_key=key,
        )
    from langchain_anthropic import ChatAnthropic

    return ChatAnthropic(model=chosen, temperature=0, max_tokens=700, timeout=60, max_retries=2)


def parser_prompt(platforms: Sequence[str]) -> str:
    banks = ", ".join(sorted(BANK_ALIASES))
    names = ", ".join(sorted(platform.casefold() for platform in platforms))
    return (
        "You turn a shopper's request for Indian food-delivery or quick-commerce apps into "
        "structured data. Extract only what the shopper states; never guess.\n"
        "- lines: each product wanted. name is the product as the shopper said it, without "
        "quantity or size words (for example 'Coca-Cola', not 'Coca-Cola 750 ml'). quantity is "
        "how many (1 if not stated). size_label is the pack size if stated, such as '750 ml', "
        "'1 L' or '52 g', otherwise null.\n"
        f"- bank: the bank of the card they will pay with, one of: {banks}. Use null if no card "
        "is mentioned or they say they have no card.\n"
        "- is_first_order: true only if they say it is their first order or they are new to "
        "the app.\n"
        f"- memberships: apps whose paid membership they hold, using these names: {names} "
        "(for example 'Swiggy One' means 'swiggy').\n"
        "If the request names no products, return an empty lines list."
    )


def normalize_bank(value: str | None) -> str | None:
    """Map what the model said to one of the known bank keys, or None."""
    if not value:
        return None
    wanted = value.strip().casefold()
    for key, names in BANK_ALIASES.items():
        if wanted == key or wanted in (name.casefold() for name in names):
            return key
    return None


def normalize_memberships(values: Sequence[str], platforms: Sequence[str]) -> frozenset[str]:
    """Keep the known platforms mentioned in the model's membership strings."""
    found: set[str] = set()
    for value in values:
        for platform in platforms:
            if platform.casefold() in value.casefold():
                found.add(platform.casefold())
    return frozenset(found)


def to_parsed(raw: LlmParse, platforms: Sequence[str]) -> ParsedRequest:
    if not raw.lines:
        raise ValueError("no items found in the request")
    return ParsedRequest(
        lines=tuple(
            BasketLine(
                name=line.name.strip(),
                quantity=line.quantity,
                size_label=(line.size_label or "").strip() or None,
            )
            for line in raw.lines
        ),
        bank=normalize_bank(raw.bank),
        is_first_order=raw.is_first_order,
        memberships=normalize_memberships(raw.memberships, platforms),
    )


def make_parser(structured: Any, platforms: Sequence[str]) -> RequestParser:
    """A parser from a structured-output model. Any model failure becomes a ValueError."""
    system = parser_prompt(platforms)

    def parse(text: str) -> ParsedRequest:
        try:
            raw = structured.invoke([("system", system), ("human", text)])
        except Exception as exc:
            raise ParserUnavailable(f"model call failed: {exc}") from exc
        return to_parsed(raw, platforms)

    return parse


def claude_parser(llm: Any, platforms: Sequence[str]) -> RequestParser:
    return make_parser(llm.with_structured_output(LlmParse), platforms)


def _in_rupees(value: Any) -> Any:
    """Replace every *_paise amount with a ready-to-copy 'Rs 12.00' string."""
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for key, item in value.items():
            name = key.removesuffix("_paise")
            out[name] = rupees(item) if key != name and item is not None else _in_rupees(item)
        return out
    if isinstance(value, list):
        return [_in_rupees(item) for item in value]
    return value


def prompt_facts(facts: ExplanationFacts) -> str:
    """The fact sheet shown to the model, with amounts already in rupees."""
    return json.dumps(_in_rupees(facts.model_dump(mode="json")), indent=2, ensure_ascii=False)


def message_text(message: Any) -> str:
    content = message.content
    if isinstance(content, str):
        return content
    return "".join(block if isinstance(block, str) else block.get("text", "") for block in content)


def make_explainer(llm: Any) -> Explainer:
    """An explainer that asks the model to phrase the facts; failures raise ExplainerError."""

    def explain(facts: ExplanationFacts) -> str:
        if not facts.ranking:
            return template_explainer(facts)
        try:
            message = llm.invoke([("system", EXPLAINER_PROMPT), ("human", prompt_facts(facts))])
        except Exception as exc:
            raise ExplainerError(str(exc)) from exc
        return message_text(message).strip()

    return explain
