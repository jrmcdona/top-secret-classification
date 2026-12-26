"""One trace for each item, in Application Insights, though five containers work on it.

The trace's number is made from the item's, so every container finds the same trace and nothing has to be passed on.
No tip, name, or model's answer is ever put in a trace.
"""
import hashlib
import os
from contextlib import contextmanager

from opentelemetry import trace
from opentelemetry.trace import NonRecordingSpan, SpanContext, SpanKind, TraceFlags

_tracer = trace.get_tracer("dragnet")


def start(name: str) -> None:
    """Without the setting, as in the tests, tracing does nothing."""
    if not os.environ.get("APPLICATIONINSIGHTS_CONNECTION_STRING"):
        return
    os.environ.setdefault("OTEL_SERVICE_NAME", f"dragnet-{name}")
    from azure.monitor.opentelemetry import configure_azure_monitor
    # The libraries' own tracing is off: each agent asks Cosmos DB for news every second, and that would bury the rest.
    off = {n: {"enabled": False} for n in ("azure_sdk", "django", "fastapi", "flask", "psycopg2", "requests", "urllib", "urllib3")}
    configure_azure_monitor(logger_name="dragnet", sampling_ratio=1.0, instrumentation_options=off)


@contextmanager
def step(name: str, item_id: str, **about):
    h = hashlib.sha256(item_id.encode()).digest()
    parent = SpanContext(int.from_bytes(h[:16]), int.from_bytes(h[16:24]), is_remote=True, trace_flags=TraceFlags(TraceFlags.SAMPLED))
    with _tracer.start_as_current_span(name, trace.set_span_in_context(NonRecordingSpan(parent)), SpanKind.CONSUMER,
                                       attributes={"item": item_id, **about}, record_exception=False) as span:
        yield span


@contextmanager
def model_call(model: str):
    with _tracer.start_as_current_span(f"model {model}", kind=SpanKind.CLIENT, attributes={"model": model}, record_exception=False) as span:
        yield span
