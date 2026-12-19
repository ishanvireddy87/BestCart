"""Local tracing: one JSON line per agent step, in a file you choose. No account, no network.

Set BESTCART_TRACE_FILE to a path to switch it on; leave it blank and nothing is written.
A record holds the step name, a start time, a duration in whole milliseconds, a status and a
few counts. It never holds the request text, prices or exception messages, because those can
carry what the user typed. A failure to write is swallowed: tracing must never break a run.
Everything here is standard library, so it sits at the bottom of the dependency order.
"""

import json
import os
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from statistics import median_low
from typing import Any, Protocol

TRACE_FILE_VAR = "BESTCART_TRACE_FILE"


@dataclass
class Span:
    status: str = "ok"
    attrs: dict[str, Any] = field(default_factory=dict)


class Tracer(Protocol):
    def span(self, trace_id: str, name: str) -> AbstractContextManager[Span]: ...


class NullTracer:
    """Records nothing. The default, so behaviour is unchanged unless tracing is switched on."""

    @contextmanager
    def span(self, trace_id: str, name: str) -> Iterator[Span]:
        yield Span()


def _utc_now() -> datetime:
    return datetime.now(UTC)


class FileTracer:
    """Appends one JSON line per span to `path`. Durations are whole milliseconds."""

    def __init__(
        self,
        path: Path,
        clock_ns: Callable[[], int] = time.perf_counter_ns,
        now: Callable[[], datetime] = _utc_now,
    ) -> None:
        self.path = path
        self._clock_ns = clock_ns
        self._now = now
        self._lock = threading.Lock()

    @contextmanager
    def span(self, trace_id: str, name: str) -> Iterator[Span]:
        span = Span()
        started = self._now()
        begin = self._clock_ns()
        try:
            yield span
        except Exception as exc:
            if span.status == "ok":
                span.status = "error"
            span.attrs["error_type"] = type(exc).__name__
            raise
        finally:
            elapsed_ms = (self._clock_ns() - begin) // 1_000_000
            self._write(trace_id, name, started, elapsed_ms, span)

    def _write(
        self, trace_id: str, name: str, started: datetime, elapsed_ms: int, span: Span
    ) -> None:
        record = {
            "trace_id": trace_id,
            "step": name,
            "started_at": started.isoformat(),
            "duration_ms": elapsed_ms,
            "status": span.status,
            **span.attrs,
        }
        line = json.dumps(record, sort_keys=True)
        try:
            with self._lock:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as handle:
                    handle.write(line + "\n")
        except OSError:
            pass  # tracing must never break a run


def tracer_from_env(env: Mapping[str, str] | None = None) -> Tracer:
    source = os.environ if env is None else env
    path = source.get(TRACE_FILE_VAR, "").strip()
    return FileTracer(Path(path)) if path else NullTracer()


def read_trace(path: Path) -> list[dict[str, Any]]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def summarize(records: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, int]]:
    """Per step: how many times it ran, and its median and maximum duration in milliseconds."""
    durations: dict[str, list[int]] = {}
    for record in records:
        durations.setdefault(record["step"], []).append(int(record["duration_ms"]))
    return {
        step: {"count": len(values), "median_ms": median_low(values), "max_ms": max(values)}
        for step, values in sorted(durations.items())
    }
