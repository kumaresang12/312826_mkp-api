#any default configuration/environment variables for the application will be stored here
import os

KEYCLOAK_BASE_URL = os.getenv("KEYCLOAK_BASE_URL")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM")
KEYCLOAK_CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID")
KEYCLOAK_CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET")
KEYCLOAK_REDIRECT_URI = os.getenv("KEYCLOAK_REDIRECT_URI")
KEYCLOAK_EXCHANGE_CLIENT_ID = os.getenv("KEYCLOAK_EXCHANGE_CLIENT_ID") or "canvas-backend-core"
KEYCLOAK_EXCHANGE_CLIENT_SECRET = os.getenv("KEYCLOAK_EXCHANGE_CLIENT_SECRET") or ""
KEYCLOAK_TOKEN_EXCHANGE_AUDIENCE = (
    os.getenv("KEYCLOAK_TOKEN_EXCHANGE_AUDIENCE")
    or os.getenv("KEYCLOAK_CLIENT_ID")
    or "marketplace-backend-core"
)
AUTH_ENABLE_TOKEN_EXCHANGE = (
    os.getenv("AUTH_ENABLE_TOKEN_EXCHANGE") or "true"
).lower() in ("1", "true", "yes")

AUTH_TOKEN_EXCHANGE_REQUIRED = (
    os.getenv("AUTH_TOKEN_EXCHANGE_REQUIRED") or "false"
).lower() in ("1", "true", "yes")
# TEMP debug only: log full JWTs in pod logs so you can jwt.io-decode claims.
# Keep false in shared/prod environments — tokens are secrets.
AUTH_DEBUG_LOG_TOKEN = (
    os.getenv("AUTH_DEBUG_LOG_TOKEN") or "false"
).lower() in ("1", "true", "yes")
FERNET_KEY=os.getenv("FERNET_KEY")
CALLBACK_URL = os.getenv("CALLBACK_URL")
CLOUDFRONT_PRIV_KEY_PATH = os.getenv("CLOUDFRONT_PRIV_KEY_PATH")
CLOUDFRONT_KEY_ID = os.getenv("CLOUDFRONT_KEY_ID")
CLOUDFRONT_DNS = os.getenv("CLOUDFRONT_DNS")
CLOUDFRONT_COOKIE_EXPIRE_TIME = os.getenv("CLOUDFRONT_COOKIE_EXPIRE_TIME","1")
CLOUDFRONT_DNS_ROOT_DOMAIN = os.getenv("CLOUDFRONT_DNS_ROOT_DOMAIN")
SECRET_STORE_MCP_URL = os.getenv("SECRET_STORE_MCP_URL")
CLOUDFRONT_COOKIE_PATHS = os.getenv("CLOUDFRONT_COOKIE_PATHS", "/contribution")
CLOUDFRONT_COOKIE_PATHS_LIST = [p.strip() if p.startswith("/") else f"/{p.strip()}" for p in CLOUDFRONT_COOKIE_PATHS.split(",") if p]
KAFKA_BOOTSTRAP_SERVERS = os.getenv('KAFKA_BOOTSTRAP_SERVERS')
KAFKA_SECURITY_PROTOCOL = os.getenv('KAFKA_SECURITY_PROTOCOL')
KAFKA_SASL_MECHANISM = os.getenv('KAFKA_SASL_MECHANISM')
KAFKA_SASL_USERNAME = os.getenv('KAFKA_SASL_USERNAME')
KAFKA_SASL_PASSWORD = os.getenv('KAFKA_SASL_PASSWORD')
KAFKA_TOPIC_FOR_CHECKOUT = os.getenv('KAFKA_CHECKOUT_TOPIC')
BASE_PATH = os.getenv('BASE_PATH', 'riai')
AWS_ACCESS_KEY_ID = os.getenv("AWS_ACCESS_KEY_ID")
AWS_SECRET_ACCESS_KEY = os.getenv("AWS_SECRET_ACCESS_KEY")
AZURE_SUBSCRIPTION_ID = os.getenv("AZURE_SUBSCRIPTION_ID")
AZURE_TENANT_ID = os.getenv("AZURE_TENANT_ID")
AZURE_CLIENT_ID = os.getenv("AZURE_CLIENT_ID")
AZURE_CLIENT_SECRET = os.getenv("AZURE_CLIENT_SECRET")
GCP_CREDENTIALS_JSON = os.getenv("GCP_CREDENTIALS_JSON")
FOUNDRY_API_KEY = os.getenv("FOUNDRY_API_KEY")
REDIS_URL = os.getenv("REDIS_URL")
REDIS_PASSWORD = os.getenv("REDIS_PASSWORD")
AUTH_SESSION_COOKIE_NAME = os.getenv("AUTH_SESSION_COOKIE_NAME") or "canvas_bff_session"
AUTH_SESSION_KEY_TEMPLATES = os.getenv("AUTH_SESSION_KEY_TEMPLATES") or (
    "auth:bff:session:{session_id},"
    "bff:session:{session_id},"
    "session:{session_id},"
    "{session_id}"
)
AUTH_SESSION_TOUCH_TTL = (os.getenv("AUTH_SESSION_TOUCH_TTL") or "false").lower() in (
    "1",
    "true",
    "yes",
)
AUTH_SESSION_ACCESS_TOKEN_PATHS = os.getenv("AUTH_SESSION_ACCESS_TOKEN_PATHS") or (
    "access_token,token.access_token,tokens.access_token,auth.access_token,"
    "token,auth.token,oauth.access_token,user.access_token"
)
AUTH_SESSION_USER_ID_PATHS = os.getenv("AUTH_SESSION_USER_ID_PATHS") or (
    "user_id,sub,user.id,profile.sub,auth.user_id,claims.sub,"
    "userinfo.sub,user.sub,userinfo.user_id"
)

MARKETPLACE_ROLES_CLIENT_ID = (
    os.getenv("MARKETPLACE_ROLES_CLIENT_ID")
    or "marketplace-backend-core,marketplace-web-core"
)
AUTH_ALLOW_BEARER_FALLBACK = (
    os.getenv("AUTH_ALLOW_BEARER_FALLBACK") or "true"
).lower() in (
    "1",
    "true",
    "yes",
)
SESSION_TTL_SECONDS = int(os.getenv("AUTH_SESSION_TTL_SECONDS") or "3600")