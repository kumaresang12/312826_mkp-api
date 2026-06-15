import os
import uvicorn
import requests
import threading
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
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

app = FastAPI(root_path=f"/{BASE_PATH}/marketplace-api", lifespan=lifespan)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=[os.getenv("APP_URL"), "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "PATCH"],
    allow_headers=["Content-Type", "Authorization", "Accept"],
)

# REST routes
app.include_router(router)

# Middleware: Token Validation 
# @app.middleware("http")
# async def require_auth_for_graphql(request: Request, call_next):
#     protected_paths = ("/graphql", "/getcookies")
#     if request.url.path.startswith(protected_paths):
#         auth_header = request.headers.get("authorization")
#         if not auth_header or not auth_header.startswith("Bearer "):
#             return JSONResponse(
#                 status_code=401,
#                 content={"detail": "Authorization Bearer token required"},
#             )
#         token = auth_header.split(" ", 1)[1]
#         try:
#             # Backend Keycloak token introspection
#             keycloak_url = (
#                 f"{os.getenv('KEYCLOAK_BASE_URL')}/realms/{os.getenv('KEYCLOAK_REALM')}"
#                 "/protocol/openid-connect/token/introspect"
#             )
#             data = {
#                 "token": token,
#                 "client_id": os.getenv("KEYCLOAK_CLIENT_ID"),
#                 "client_secret": os.getenv("KEYCLOAK_CLIENT_SECRET")
#             }

#             resp = requests.post(keycloak_url, data=data)
#             resp.raise_for_status()
#             token_data = resp.json()

#             if not token_data.get("active"):
#                 raise Exception("Inactive token")

#             # Check audience claim
#             expected_aud = os.getenv("KEYCLOAK_CLIENT_ID")
#             aud_claim = token_data.get("aud")
#             if isinstance(aud_claim, list):
#                 if expected_aud not in aud_claim:
#                     raise Exception("Token audience invalid")
#             else:
#                 if aud_claim != expected_aud:
#                     raise Exception("Token audience invalid")

#             # attach user info to request.state
#             request.state.user = {
#                 "username": token_data.get("username").split("@")[0],
#                 "email": token_data.get("email"),
#                 "roles": token_data.get("resource_access", {}).get("marketplace-backend-core", {}).get("roles", [])
#             }

#         except Exception:
#             return JSONResponse(
#                 status_code=401,
#                 content={"detail": "Invalid or expired token"},
#             )
#     return await call_next(request)

async def graphql_context(request: Request):
    return {
        "request": request,
        "user": {
            "username": "soumee.giri@accenture.com",
            "email": "soumee.giri@accenture.com",
            # "roles": ["admin"],
            "roles": ["contributor"],
            # "groups": ["Marketing", "Finance","Operations","Human Resources"],
            "groups": ["/Marketing", "/Finance"],
        },
        "kafka_producer": getattr(request.app.state, "kafka_producer", None),
    }


# GraphQL App
graphql_app = GraphQLApp(schema, context_value=graphql_context)
app.mount("/graphql", graphql_app)

if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8030, reload=True)