"""Tests for the Claude-backed parser and explainer, with fakes: no network and no key."""

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from bestcart.agent.explain import (
    AppliedOffer,
    ExplainerError,
    ExplanationFacts,
    PlatformFacts,
    template_explainer,
)
from bestcart.agent.llm import (
    DEFAULT_MODEL,
    EXPLAINER_PROMPT,
    LlmLine,
    LlmParse,
    build_llm,
    claude_parser,
    load_env_file,
    make_explainer,
    message_text,
    normalize_bank,
    normalize_memberships,
    parser_prompt,
    prompt_facts,
)

PLATFORMS = ("Swiggy", "Zomato", "Zepto")
ALPHA = PlatformFacts(
    platform="Alpha",
    total_paise=12000,
    items_paise=10000,
    fees_paise=3000,
    discounts_paise=1000,
    applied=(AppliedOffer(code="SAVE10", amount_paise=1000),),
)
BETA = PlatformFacts(
    platform="Beta", total_paise=13500, items_paise=11000, fees_paise=2500, discounts_paise=0
)
FACTS = ExplanationFacts(
    ranking=(ALPHA, BETA),
    saving_vs_next_paise=1500,
    saving_vs_worst_paise=1500,
)


class FakeStructured:
    def __init__(self, result=None, error=None) -> None:
        self.result, self.error, self.messages = result, error, None

    def invoke(self, messages):
        self.messages = messages
        if self.error:
            raise self.error
        return self.result


class FakeModel:
    def __init__(self, *, result=None, reply=None, error=None) -> None:
        self.structured = FakeStructured(result, error)
        self.reply, self.error, self.messages, self.schema = reply, error, None, None

    def with_structured_output(self, schema):
        self.schema = schema
        return self.structured

    def invoke(self, messages):
        self.messages = messages
        if self.error:
            raise self.error
        return SimpleNamespace(content=self.reply)


def test_the_env_file_is_loaded_without_overriding_real_variables(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("BESTCART_T_KEEP", "real")
    env = tmp_path / ".env"
    env.write_text(
        '# a comment\n\nno equals sign\nBESTCART_T_A="quoted value"\nBESTCART_T_B=plain\n'
        "BESTCART_T_KEEP=overridden\n",
        encoding="utf-8",
    )
    try:
        load_env_file(env)
        assert os.environ["BESTCART_T_A"] == "quoted value"
        assert os.environ["BESTCART_T_B"] == "plain"
        assert os.environ["BESTCART_T_KEEP"] == "real"
    finally:
        os.environ.pop("BESTCART_T_A", None)
        os.environ.pop("BESTCART_T_B", None)
    load_env_file(tmp_path / "missing.env")


def test_build_llm_needs_a_key_and_picks_the_model(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    none = tmp_path / "none.env"
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("BESTCART_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        build_llm(env_path=none)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        build_llm(env_path=none)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key-not-real")

    def model_of(llm) -> set:
        return {getattr(llm, "model", None), getattr(llm, "model_name", None)}

    assert DEFAULT_MODEL in model_of(build_llm(env_path=none))
    assert "claude-sonnet-5-5" in model_of(build_llm("claude-sonnet-5-5", env_path=none))
    monkeypatch.setenv("BESTCART_MODEL", "claude-opus-5-5")
    assert "claude-opus-5-5" in model_of(build_llm(env_path=none))


def test_the_parser_prompt_lists_the_known_banks_and_platforms() -> None:
    prompt = parser_prompt(PLATFORMS)
    for word in ("hdfc", "kotak", "sbi", "amex", "swiggy", "zomato", "zepto", "first order"):
        assert word in prompt


def test_banks_and_memberships_are_mapped_to_known_keys() -> None:
    assert normalize_bank("State Bank of India") == "sbi"
    assert normalize_bank(" HDFC Bank ") == "hdfc"
    assert normalize_bank("hdfc") == "hdfc"
    assert normalize_bank("Some Unknown Bank") is None
    assert normalize_bank(None) is None
    assert normalize_bank("") is None
    found = normalize_memberships(["Swiggy One", "ZOMATO gold", "Netflix"], PLATFORMS)
    assert found == frozenset({"swiggy", "zomato"})


def test_the_parser_turns_the_models_structure_into_a_parsed_request() -> None:
    raw = LlmParse(
        lines=[
            LlmLine(name=" Lay's Classic ", quantity=2),
            LlmLine(name="Coca-Cola", size_label=" 750 ml "),
            LlmLine(name="Milk", size_label=""),
        ],
        bank="State Bank of India",
        is_first_order=True,
        memberships=["Swiggy One"],
    )
    model = FakeModel(result=raw)
    parse = claude_parser(model, PLATFORMS)
    parsed = parse("two lays and a coke")
    assert model.schema is LlmParse
    assert model.structured.messages == [
        ("system", parser_prompt(PLATFORMS)),
        ("human", "two lays and a coke"),
    ]
    assert [(line.name, line.quantity, line.size_label) for line in parsed.lines] == [
        ("Lay's Classic", 2, None),
        ("Coca-Cola", 1, "750 ml"),
        ("Milk", 1, None),
    ]
    assert parsed.bank == "sbi"
    assert parsed.is_first_order
    assert parsed.memberships == frozenset({"swiggy"})


def test_a_parse_without_items_or_a_failed_call_is_a_value_error() -> None:
    empty = claude_parser(FakeModel(result=LlmParse(lines=[])), PLATFORMS)
    with pytest.raises(ValueError, match="no items"):
        empty("hello")
    broken = claude_parser(FakeModel(error=RuntimeError("boom")), PLATFORMS)
    with pytest.raises(ValueError, match="model call failed: boom"):
        broken("two lays")


def test_the_fact_sheet_shows_rupees_not_paise() -> None:
    data = json.loads(prompt_facts(FACTS))
    assert data["ranking"][0]["total"] == "Rs 120.00"
    assert data["ranking"][0]["applied"][0] == {"code": "SAVE10", "amount": "Rs 10.00"}
    assert data["saving_vs_next"] == "Rs 15.00"
    assert "paise" not in json.dumps(data)
    empty = json.loads(prompt_facts(ExplanationFacts(unpriced=("Delta: missing milk",))))
    assert empty["saving_vs_next"] is None


def test_the_explainer_sends_the_facts_and_returns_the_models_text() -> None:
    model = FakeModel(reply="  Alpha is cheapest at Rs 120.00.  ")
    assert make_explainer(model)(FACTS) == "Alpha is cheapest at Rs 120.00."
    system, human = model.messages
    assert system == ("system", EXPLAINER_PROMPT)
    assert human == ("human", prompt_facts(FACTS))


def test_message_text_joins_content_blocks() -> None:
    blocks = [{"type": "text", "text": "a"}, "b", {"type": "tool_use"}]
    assert message_text(SimpleNamespace(content=blocks)) == "ab"
    assert message_text(SimpleNamespace(content="plain")) == "plain"


def test_nothing_priced_means_the_template_and_no_model_call() -> None:
    empty = ExplanationFacts(unpriced=("Delta: missing milk",))
    model = FakeModel(error=RuntimeError("must not be called"))
    assert make_explainer(model)(empty) == template_explainer(empty)


def test_a_failed_model_call_raises_explainer_error() -> None:
    with pytest.raises(ExplainerError, match="boom"):
        make_explainer(FakeModel(error=RuntimeError("boom")))(FACTS)


def test_an_unknown_provider_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BESTCART_PROVIDER", "nonesuch")
    with pytest.raises(RuntimeError, match="unknown BESTCART_PROVIDER"):
        build_llm(env_path=tmp_path / "none.env")


def test_gemini_needs_its_own_key_and_honours_the_model_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    none = tmp_path / "none.env"
    monkeypatch.setenv("BESTCART_PROVIDER", "gemini")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    monkeypatch.delenv("BESTCART_MODEL", raising=False)
    with pytest.raises(RuntimeError, match="GOOGLE_API_KEY"):
        build_llm(env_path=none)
    monkeypatch.setenv("GOOGLE_API_KEY", "test-key-not-real")
    assert "gemini-flash-latest" in str(build_llm(env_path=none).model)
    assert "gemini-test-model" in str(build_llm("gemini-test-model", env_path=none).model)
