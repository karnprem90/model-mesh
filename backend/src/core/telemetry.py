"""
ModelMesh OpenTelemetry Setup
=============================

WHY THIS EXISTS:
    Observability is not optional in production AI infrastructure.
    When a request takes 8 seconds, you need to know:
    - Was it routing? (10ms)
    - Was it the provider call? (7.5s)
    - Was it a retry? (yes, two retries)

    OpenTelemetry gives us distributed tracing — a tree of "spans" that
    show exactly what happened during a request and how long each step took.

WHY OpenTelemetry and not custom timing:
    - Vendor-neutral: export to Jaeger, Zipkin, Datadog, Grafana Tempo
    - Standard: every major language/framework has OTel instrumentation
    - Auto-instrumentation: FastAPI and httpx spans are generated automatically
    - Context propagation: trace IDs flow across HTTP calls (future: to providers)

    Alternative: Manual `time.time()` calls — works for basic latency,
    but no trace tree, no cross-service correlation, no visualization.

FOR MVP:
    We set up the tracer and enable FastAPI auto-instrumentation.
    In development, traces are logged to console.
    In production, you'd configure an OTLP exporter to send to Jaeger/Tempo.
"""

from opentelemetry import trace
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

from src.core.config import get_settings
from src.core.logging import get_logger

logger = get_logger(__name__)


def setup_telemetry(app) -> None:
    """
    Initialize OpenTelemetry tracing.

    Call this during app startup (in main.py).

    Sets up:
    1. A TracerProvider with service name
    2. A ConsoleSpanExporter for development (replace with OTLP for production)
    3. FastAPI auto-instrumentation (every request gets a span automatically)
    """
    settings = get_settings()

    # Resource describes the service producing telemetry
    resource = Resource.create(
        {
            "service.name": settings.app_name,
            "service.version": "0.1.0",
            "deployment.environment": settings.app_env,
        }
    )

    # TracerProvider is the entry point for creating spans
    provider = TracerProvider(resource=resource)

    # In development, print spans to console for visibility.
    # In production, replace ConsoleSpanExporter with OTLPSpanExporter:
    #   from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    #   exporter = OTLPSpanExporter(endpoint="http://tempo:4317")
    if settings.is_development:
        exporter = ConsoleSpanExporter()
        provider.add_span_processor(BatchSpanProcessor(exporter))

    trace.set_tracer_provider(provider)

    # Auto-instrument FastAPI — every incoming request gets a span
    FastAPIInstrumentor.instrument_app(app)

    logger.info("telemetry_initialized", service=settings.app_name)


def get_tracer(name: str) -> trace.Tracer:
    """
    Get a named tracer for creating custom spans.

    Usage:
        tracer = get_tracer(__name__)
        with tracer.start_as_current_span("routing.resolve") as span:
            span.set_attribute("strategy", "cheapest")
            result = resolve_route(...)
    """
    return trace.get_tracer(name)
