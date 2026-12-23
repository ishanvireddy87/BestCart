"""The BestCart HTTP API.

Run it with: uvicorn bestcart.api.app:create_app --factory
Everything the app needs is passed in through `Deps`, so tests use a scripted parser and
fixture platforms, and a real run reads the configured model from `.env`.
"""

import os
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from bestcart.adapters.base import PlatformAdapter
from bestcart.agent.checkpoint import memory_checkpointer
from bestcart.agent.explain import template_explainer
from bestcart.agent.graph import RequestParser, build_graph, resume_agent, run_agent
from bestcart.agent.llm import build_llm, claude_parser, make_explainer
from bestcart.agent.state import PlatformResult, SavedSettings
from bestcart.api.auth import Auth, auth_routes, cookie_secure
from bestcart.api.catalog import CatalogSource, catalog_routes
from bestcart.api.schemas import (
    AnswerRequest,
    CompareRequest,
    CompareResponse,
    DataOut,
    DiscountOut,
    FeeOut,
    PlatformInfo,
    PlatformOut,
    SkippedOut,
)
from bestcart.api.shopping import TermsSource, shopping_routes
from bestcart.catalog.models import Catalog
from bestcart.checkout.estimate import PlatformTerms
from bestcart.db.lists import ListStore, open_lists
from bestcart.db.records import ComparisonRecord, PlatformRecord
from bestcart.db.store import HistoryStore, open_history
from bestcart.db.users import AccountStore, open_accounts
from bestcart.matching.embed import Embedder, SentenceTransformerEmbedder
from bestcart.sources import build_adapters
from bestcart.tracing import Tracer, tracer_from_env


class ModelNotConfigured(Exception):
    """No language model could be built from the environment."""


@dataclass
class Deps:
    """Everything the API needs. `parser=None` means: build the configured model on first use."""

    adapters: Mapping[str, PlatformAdapter]
    embedder: Embedder
    parser: RequestParser | None = None
    explainer: Any = None
    today: Callable[[], date] = date.today
    new_id: Callable[[], str] = lambda: uuid.uuid4().hex
    store: HistoryStore | None = None
    tracer: Tracer | None = None
    accounts: AccountStore | None = None
    catalog: Catalog | None = None
    lists: ListStore | None = None
    terms: Mapping[str, PlatformTerms] | None = None


def default_deps() -> Deps:
    return Deps(
        adapters=build_adapters(),
        embedder=SentenceTransformerEmbedder(),
        tracer=tracer_from_env(),
    )


WEB_DIR_VAR = "BESTCART_WEB_DIR"


def default_web_dir() -> Path:
    """The built web app: $BESTCART_WEB_DIR if set, else web/dist at the repository root."""
    configured = os.environ.get(WEB_DIR_VAR, "").strip()
    if configured:
        return Path(configured)
    return Path(__file__).resolve().parents[3] / "web" / "dist"


def question_parts(question: Any) -> tuple[str, tuple[str, ...]]:
    """The question text and answer options, whether the graph gave a dict or plain text."""
    if isinstance(question, Mapping):
        options = tuple(str(option) for option in question.get("options", ()))
        return str(question.get("question", "")), options
    return str(question), ()


def to_platform(result: PlatformResult) -> PlatformOut:
    breakdown = result.breakdown
    if breakdown is None:
        return PlatformOut(
            platform=result.platform,
            synthetic=result.synthetic,
            complete=False,
            missing=result.missing,
            problem=result.problem,
        )
    return PlatformOut(
        platform=result.platform,
        synthetic=result.synthetic,
        complete=result.complete,
        total_paise=result.total_paise,
        items_subtotal_paise=breakdown.items_subtotal_paise,
        fees_total_paise=breakdown.fees_total_paise,
        discounts_total_paise=breakdown.discounts_total_paise,
        fees=tuple(
            FeeOut(
                kind=str(line.kind),
                listed_paise=line.listed_paise,
                charged_paise=line.charged_paise,
                waived_reason=line.waived_reason,
            )
            for line in breakdown.fee_lines
        ),
        discounts=tuple(
            DiscountOut(code=line.code, kind=str(line.kind), amount_paise=line.amount_paise)
            for line in breakdown.discount_lines
        ),
        skipped_offers=tuple(
            SkippedOut(code=skipped.code, reason=skipped.reason)
            for skipped in breakdown.skipped_offers
        ),
        missing=result.missing,
        problem=result.problem,
    )


def data_labels(ranking: list[PlatformResult]) -> DataOut:
    live = sorted(r.platform for r in ranking if not r.synthetic)
    synthetic = sorted(r.platform for r in ranking if r.synthetic)
    return DataOut(live=tuple(live), synthetic=tuple(synthetic))


def to_record(text: str, as_of: date, response: CompareResponse) -> ComparisonRecord:
    return ComparisonRecord(
        request_text=text,
        as_of=as_of,
        explanation=response.explanation,
        explanation_source=response.explanation_source,
        warnings=response.warnings,
        platforms=tuple(
            PlatformRecord(
                platform=p.platform,
                synthetic=p.synthetic,
                complete=p.complete,
                total_paise=p.total_paise,
                items_subtotal_paise=p.items_subtotal_paise,
                fees_total_paise=p.fees_total_paise,
                discounts_total_paise=p.discounts_total_paise,
                missing=p.missing,
                problem=p.problem,
            )
            for p in response.ranking
        ),
    )


class Service:
    """Runs comparisons, remembers runs waiting for an answer, and saves finished ones.

    `user_id` is the signed-in person, or None for a guest. With accounts on, a guest's
    comparison is answered but not kept. With accounts off, everything is kept for everyone.
    """

    def __init__(self, deps: Deps) -> None:
        self.deps = deps
        self._graph: Any = None
        self._pending: dict[str, tuple[str, date, int | None]] = {}

    def graph(self) -> Any:
        if self._graph is None:
            adapters = dict(self.deps.adapters)
            if self.deps.parser is None:
                try:
                    llm = build_llm()
                except (RuntimeError, ImportError, ValueError) as exc:
                    raise ModelNotConfigured(str(exc)) from exc
                parser = claude_parser(llm, sorted(adapters))
                explainer = self.deps.explainer or make_explainer(llm)
            else:
                parser = self.deps.parser
                explainer = self.deps.explainer or template_explainer
            self._graph = build_graph(
                parser,
                adapters,
                self.deps.embedder,
                explainer=explainer,
                max_clarifications=1,
                checkpointer=memory_checkpointer(),
                tracer=self.deps.tracer,
            )
        return self._graph

    def compare(
        self,
        text: str,
        as_of: date | None,
        user_id: int | None = None,
        saved: SavedSettings | None = None,
    ) -> CompareResponse:
        graph = self.graph()
        thread = self.deps.new_id()
        day = as_of or self.deps.today()
        result = run_agent(graph, text, day, thread_id=thread, saved=saved)
        return self._respond(thread, result, text, day, user_id)

    def answer(self, thread: str, answer: str, user_id: int | None = None) -> CompareResponse:
        pending = self._pending.get(thread)
        if pending is None or pending[2] != user_id:
            raise HTTPException(status_code=404, detail="no run is waiting for an answer")
        text, day, _owner = pending
        result = resume_agent(self.graph(), thread, answer)
        return self._respond(thread, result, text, day, user_id)

    def history(self, limit: int, user_id: int | None = None) -> list[ComparisonRecord]:
        store = self._store()
        return store.recent(limit) if user_id is None else store.recent(limit, user_id)

    def history_item(self, comparison_id: int, user_id: int | None = None) -> ComparisonRecord:
        store = self._store()
        record = store.get(comparison_id) if user_id is None else store.get(comparison_id, user_id)
        if record is None:
            raise HTTPException(status_code=404, detail="no such comparison")
        return record

    def _store(self) -> HistoryStore:
        if self.deps.store is None:
            raise HTTPException(
                status_code=503, detail="history is not set up; run: alembic upgrade head"
            )
        return self.deps.store

    def _respond(
        self,
        thread: str,
        result: dict[str, Any],
        text: str,
        day: date,
        user_id: int | None,
    ) -> CompareResponse:
        warnings = tuple(result.get("warnings", ()))
        if "error" in result:
            self._pending.pop(thread, None)
            return CompareResponse(status="error", error=result["error"], warnings=warnings)
        if "question" in result:
            self._pending[thread] = (text, day, user_id)
            question, options = question_parts(result["question"])
            return CompareResponse(
                status="needs_clarification",
                thread_id=thread,
                question=question,
                options=options,
                warnings=warnings,
            )
        self._pending.pop(thread, None)
        ranking = result["ranking"]
        response = CompareResponse(
            status="done",
            ranking=tuple(to_platform(item) for item in ranking),
            explanation=result.get("explanation"),
            explanation_source=result.get("explanation_source"),
            warnings=warnings,
            data=data_labels(ranking),
        )
        return self._save(response, text, day, user_id)

    def _save(
        self, response: CompareResponse, text: str, day: date, user_id: int | None
    ) -> CompareResponse:
        store = self.deps.store
        if store is None:
            return response
        if self.deps.accounts is not None and user_id is None:
            return response  # a guest: compared, but nothing is kept for them
        record = to_record(text, day, response)
        try:
            history_id = store.save(record) if user_id is None else store.save(record, user_id)
        except SQLAlchemyError as exc:
            note = f"history not saved: {exc.__class__.__name__}"
            return response.model_copy(update={"warnings": (*response.warnings, note)})
        return response.model_copy(update={"history_id": history_id})


def create_app(deps: Deps | None = None, web_dir: Path | None = None) -> FastAPI:
    if deps is None:
        deps = default_deps()
        deps.store = open_history()
        deps.accounts = open_accounts()
        deps.lists = open_lists()
    service = Service(deps)
    auth = Auth(deps.accounts, secure=cookie_secure())
    app = FastAPI(title="BestCart", version="0.1.0")
    app.include_router(auth_routes(auth))
    catalog_source = CatalogSource(deps.catalog)
    app.include_router(catalog_routes(catalog_source))
    app.include_router(
        shopping_routes(auth, deps.lists, catalog_source, TermsSource(deps.terms), deps.today)
    )

    @app.exception_handler(ModelNotConfigured)
    def model_not_configured(request: Request, exc: ModelNotConfigured) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": f"model not configured: {exc}"})

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/platforms")
    def platforms() -> list[PlatformInfo]:
        adapters = service.deps.adapters
        return [PlatformInfo(platform=n, synthetic=adapters[n].synthetic) for n in sorted(adapters)]

    @app.post("/compare")
    def compare(body: CompareRequest, request: Request) -> CompareResponse:
        user = auth.user(request)
        if user is None:
            return service.compare(body.request_text, body.as_of)
        saved = SavedSettings(
            bank=user.bank,
            memberships=frozenset(user.memberships),
            first_order=user.first_order,
        )
        return service.compare(body.request_text, body.as_of, user.id, saved)

    @app.post("/compare/{thread_id}/answer")
    def answer(thread_id: str, body: AnswerRequest, request: Request) -> CompareResponse:
        user = auth.user(request)
        return service.answer(thread_id, body.answer, None if user is None else user.id)

    @app.get("/history")
    def history(
        request: Request, limit: Annotated[int, Query(ge=1, le=100)] = 20
    ) -> list[ComparisonRecord]:
        return service.history(limit, auth.history_owner(request))

    @app.get("/history/{history_id}")
    def history_item(history_id: int, request: Request) -> ComparisonRecord:
        return service.history_item(history_id, auth.history_owner(request))

    if web_dir is None:
        web_dir = default_web_dir()
    if (web_dir / "index.html").is_file():
        # Mounted last, so every API route above wins over a file of the same name.
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")

    return app
