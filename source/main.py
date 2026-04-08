# main.py
import os
import uvicorn
from starlette_graphene3 import GraphQLApp
import threading
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from contextlib import asynccontextmanager
from routes.router import router
from graphqlSchema import schema
from services.auth.dependencies import get_current_identity  
from services.auth.token_service import extract_user_from_token
from confluent_kafka import Producer
from config.config import (
    KAFKA_BOOTSTRAP_SERVERS,
    KAFKA_SECURITY_PROTOCOL,
    KAFKA_SASL_MECHANISM,
    KAFKA_SASL_USERNAME,
    KAFKA_SASL_PASSWORD,
    BASE_PATH
)


def poll_loop(stop_event: threading.Event, producer_getter):
    """Continuously polls Kafka for delivery callbacks in the background."""
    while not stop_event.is_set():
        producer = producer_getter()
        if producer:
            producer.poll(0.1)
        else:
            # Avoid tight-looping when Kafka is disabled/unavailable.
            stop_event.wait(0.1)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Kafka is optional: failures here must NOT prevent the API from starting.
    app.state.kafka_producer = None
    app.state.kafka_stop_event = threading.Event()
    app.state.kafka_polling_thread = None

    try:
        kafka_conf = {
            "linger.ms": 5,
        }

        if KAFKA_BOOTSTRAP_SERVERS:
            kafka_conf["bootstrap.servers"] = KAFKA_BOOTSTRAP_SERVERS

        # Only set optional security fields when provided (avoids invalid None values).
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
        # Fail open: the rest of the API should still run.
        app.state.kafka_producer = None
        print(f"Kafka Producer init failed; continuing without Kafka. Error: {e}")

    yield 

    # Shutdown: stop polling and flush any pending messages (best effort).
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

app = FastAPI(root_path=f"/{BASE_PATH}/marketplace-api", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("APP_URL"), 'http://localhost:3000'],
    allow_credentials=True,
    allow_methods=["GET", "POST","PUT","DELETE","PATCH"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)

app.include_router(router)

async def graphql_context(request: Request):
    auth_header = request.headers.get("authorization")
    token = None

    if auth_header and auth_header.startswith("Bearer "):
        token = auth_header.split(" ", 1)[1]

    elif "access_token" in request.cookies:
        token = request.cookies.get("access_token")
    elif "id_token" in request.cookies:
        token = request.cookies.get("id_token")

    user = None

    if token:
        try:
            user = extract_user_from_token(token)
        except Exception as e:
            user = None

    return {
        "request": request,
        "user": user,
        "kafka_producer": getattr(request.app.state, "kafka_producer", None),
    }

graphql_app = GraphQLApp(
    schema,
    context_value=graphql_context
)
app.mount("/graphql", graphql_app)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8030, reload=True)


