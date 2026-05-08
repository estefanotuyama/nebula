import logging

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from app.core.config import settings

logger = logging.getLogger(__name__)


def setup_tracing() -> None:
    if not settings.PHOENIX_ENABLED:
        return

    provider = TracerProvider()
    provider.add_span_processor(
        BatchSpanProcessor(OTLPSpanExporter(endpoint=settings.PHOENIX_ENDPOINT))
    )
    trace.set_tracer_provider(provider)

    try:
        from openinference.instrumentation.openai import OpenAIInstrumentor

        OpenAIInstrumentor().instrument()
        logger.info("OpenAI auto-instrumentation enabled")
    except ImportError:
        logger.warning("openinference-instrumentation-openai not installed; skipping")

    logger.info("Phoenix tracing enabled → %s", settings.PHOENIX_ENDPOINT)
