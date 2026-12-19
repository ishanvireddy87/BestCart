"""Local tracing: one JSON line per step, nothing leaves the machine, nothing breaks a run."""

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from bestcart.tracing import FileTracer, NullTracer, read_trace, summarize, tracer_from_env

MOMENT = datetime(2026, 12, 19, 10, 0, tzinfo=UTC)


def make_tracer(path: Path) -> FileTracer:
    ticks = iter((0, 3_000_000))
    return FileTracer(path, clock_ns=lambda: next(ticks), now=lambda: MOMENT)


def test_a_span_is_written_as_one_json_line(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    with make_tracer(path).span("t1", "parse") as span:
        span.attrs["lines"] = 2
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record == {
        "trace_id": "t1",
        "step": "parse",
        "started_at": "2026-12-19T10:00:00+00:00",
        "duration_ms": 3,
        "status": "ok",
        "lines": 2,
    }
    assert isinstance(record["duration_ms"], int)


def test_an_error_is_recorded_without_its_message_and_still_raised(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    with pytest.raises(ValueError), make_tracer(path).span("t1", "search"):
        raise ValueError("secret text the user typed")
    text = path.read_text(encoding="utf-8")
    record = json.loads(text)
    assert (record["status"], record["error_type"]) == ("error", "ValueError")
    assert "secret" not in text


def test_a_status_set_before_an_exception_is_kept(tmp_path) -> None:
    path = tmp_path / "t.jsonl"
    with pytest.raises(RuntimeError), make_tracer(path).span("t1", "clarify") as span:
        span.status = "paused"
        raise RuntimeError("interrupt")
    assert json.loads(path.read_text(encoding="utf-8"))["status"] == "paused"


def test_spans_append_and_parent_folders_are_created(tmp_path) -> None:
    path = tmp_path / "a" / "b.jsonl"
    tracer = FileTracer(path)
    with tracer.span("t1", "one"):
        pass
    with tracer.span("t1", "two"):
        pass
    assert [r["step"] for r in read_trace(path)] == ["one", "two"]


def test_a_write_failure_never_breaks_the_run(tmp_path) -> None:
    tracer = FileTracer(tmp_path)  # a folder, so opening it as a file fails
    with tracer.span("t1", "parse") as span:
        span.attrs["lines"] = 1


def test_the_null_tracer_records_nothing(tmp_path) -> None:
    with NullTracer().span("t1", "parse") as span:
        span.attrs["lines"] = 1
    assert list(tmp_path.iterdir()) == []


def test_the_tracer_comes_from_the_environment(monkeypatch) -> None:
    assert isinstance(tracer_from_env({}), NullTracer)
    assert isinstance(tracer_from_env({"BESTCART_TRACE_FILE": "  "}), NullTracer)
    chosen = tracer_from_env({"BESTCART_TRACE_FILE": "x.jsonl"})
    assert isinstance(chosen, FileTracer)
    assert chosen.path == Path("x.jsonl")
    monkeypatch.setenv("BESTCART_TRACE_FILE", "y.jsonl")
    assert tracer_from_env().path == Path("y.jsonl")


def test_summarize_gives_integer_counts_medians_and_maxima(tmp_path) -> None:
    rows = [("a", 5), ("a", 1), ("a", 9), ("b", 2)]
    lines = [json.dumps({"step": step, "duration_ms": ms}) for step, ms in rows]
    path = tmp_path / "t.jsonl"
    path.write_text("\n".join(lines) + "\n\n", encoding="utf-8")
    assert summarize(read_trace(path)) == {
        "a": {"count": 3, "median_ms": 5, "max_ms": 9},
        "b": {"count": 1, "median_ms": 2, "max_ms": 2},
    }
