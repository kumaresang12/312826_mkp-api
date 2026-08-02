import os
import uvicorn
import threading
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from starlette_graphene3 import GraphQLApp
from routes.router import router
from graphqlSchema import schema
from confluent_kafka import Producer
from config.config import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_SECURITY_PROTOCOL,
    KAFKA_SASL_MECHANISM,
    KAFKA_SASL_USERNAME,
    KAFKA_SASL_PASSWORD,
    BASE_PATH
)
from services.auth.session import close_redis
from services.auth.session_security import (
    AuthError,
    authenticate_request,
    auth_error_response,
    is_protected_path,
)

# Kafka Background Polling
def poll_loop(stop_event: threading.Event, producer_getter):
    """Continuously polls Kafka for delivery callbacks in the background."""
    while not stop_event.is_set():
        producer = producer_getter()
        if producer:
            producer.poll(0.1)
        else:
            stop_event.wait(0.1)

# FastAPI Lifespan (startup/shutdown)
@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.kafka_producer = None
    app.state.kafka_stop_event = threading.Event()
    app.state.kafka_polling_thread = None

    try:
        kafka_conf = {"linger.ms": 5}
        if KAFKA_BOOTSTRAP_SERVERS:
            kafka_conf["bootstrap.servers"] = KAFKA_BOOTSTRAP_SERVERS
        if KAFKA_SECURITY_PROTOCOL:
            kafka_conf["security.protocol"] = KAFKA_SECURITY_PROTOCOL
        if KAFKA_SASL_MECHANISM:
            kafka_conf["sasl.mechanism"] = KAFKA_SASL_MECHANISM
        if KAFKA_SASL_USERNAME:
            kafka_conf["sasl.username"] = KAFKA_SASL_USERNAME
        if KAFKA_SASL_PASSWORD:
            kafka_conf["sasl.password"] = KAFKA_SASL_PASSWORD

        if "bootstrap.servers" not in kafka_conf:
            print("Kafka Producer disabled: KAFKA_BOOTSTRAP_SERVERS not set.")
        else:
            print("Starting FastAPI: Initializing Kafka Producer...")
            app.state.kafka_producer = Producer(kafka_conf)
            app.state.kafka_polling_thread = threading.Thread(
                target=poll_loop,
                args=(app.state.kafka_stop_event, lambda: app.state.kafka_producer),
                daemon=True,
            )
            app.state.kafka_polling_thread.start()
    except Exception as e:
        app.state.kafka_producer = None
        print(f"Kafka Producer init failed; continuing without Kafka. Error: {e}")

    yield

    # Shutdown: stop polling and flush any pending messages
    try:
        app.state.kafka_stop_event.set()
        t = app.state.kafka_polling_thread
        if t:
            t.join(timeout=2)
        producer = app.state.kafka_producer
        if producer:
            print("Shutting down FastAPI: Flushing remaining Kafka messages...")
            producer.flush(timeout=10)
    except Exception as e:
        print(f"Kafka shutdown cleanup failed (ignored): {e}")

    try:
        await close_redis()
    except Exception as e:
        print(f"Redis shutdown cleanup failed (ignored): {e}")

# redirect_slashes=False avoids POST /graphql → 307 /graphql/ (Apollo then fails).
app = FastAPI(
    root_path=f"/{BASE_PATH}/marketplace-api",
    lifespan=lifespan,
    redirect_slashes=False,
)

def _cors_allow_origins() -> list[str]:
    """Canvas shell may call mkp-api cross-origin (cookie session). Ingress paths stay /riai/marketplace-api."""
    origins: list[str] = []
    for raw in (
        os.getenv("CORS_ORIGINS"),
        os.getenv("APP_URL"),
        os.getenv("HOST"),
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ):
        if not raw:
            continue
        for part in str(raw).split(","):
            origin = part.strip().rstrip("/")
            if origin and origin not in origins:
                origins.append(origin)
    return origins


# CORS — credentials required so browser sends canvas_bff_session to this API host.
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_allow_origins(),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "Accept", "Cookie"],
)

# REST routes
app.include_router(router)

# Middleware: protect /graphql and /getcookies via Canvas cookie → Redis session
# (optional Bearer fallback). CDN cookies are only minted after this succeeds.
@app.middleware("http")
async def require_auth_for_protected_paths(request: Request, call_next):
    if request.method == "OPTIONS":
        return await call_next(request)

    if is_protected_path(request.url.path):
        try:
            await authenticate_request(request)
        except AuthError as exc:
            return auth_error_response(exc)
    return await call_next(request)

async def graphql_context(request: Request):
    return {
        "request": request,
        "user": getattr(request.state, "user", None),
        "access_token": getattr(request.state, "access_token", None),
        "session": getattr(request.state, "session", None),
        "kafka_producer": getattr(request.app.state, "kafka_producer", None),
    }


# GraphQL App — use add_route (not mount).
# With redirect_slashes=False, mount("/graphql") often 404s on POST /graphql
# (no trailing slash) while auth middleware still runs — exactly the cluster symptom.
graphql_app = GraphQLApp(schema, context_value=graphql_context)
app.add_route("/graphql", graphql_app)
app.add_route("/graphql/", graphql_app)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8030, reload=True)
