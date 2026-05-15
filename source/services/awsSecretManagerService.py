"""
AWS Secrets Manager integration service.

Delegates all secret operations to the Secret Store MCP server via fastmcp.Client
instead of calling boto3 directly. This keeps AWS credential handling centralised
in the MCP layer and avoids direct boto3 usage here.

Configuration (environment variables)
-------------------------------------
SECRET_STORE_MCP_URL    : URL of the Secret Store MCP HTTP server
                          (default: "http://secretstoremcp.ethan.svc.cluster.local:9000/secretstoremcp")
AWS_REGION              : AWS region for Secrets Manager (default: "us-east-1")
AWS_ACCESS_KEY_ID       : AWS access key (forwarded to the MCP tool as credentials)
AWS_SECRET_ACCESS_KEY   : AWS secret key (forwarded to the MCP tool as credentials)
AWS_KMS_KEY_ID          : KMS key ID used by the Secret Store MCP for envelope encryption
AWS_SECRET_NAME_PREFIX  : Optional prefix for the secret name
                          (default: "container-registry/")
"""

import os
import json
import base64
import logging

from fastmcp import Client
from services.encryption.encryptionData import decrypt_key

logger = logging.getLogger(__name__)

_DEFAULT_PREFIX = "container-registry/"
_DEFAULT_REGION = "us-east-1"
_DEFAULT_MCP_URL = "http://secretstoremcp.ethan.svc.cluster.local:9000/secretstoremcp"


def _normalize_b64(value: str) -> str:
    """
    Restore base64 padding that may have been stripped during transport
    (Postman/GraphQL/JSON serializers commonly drop trailing '=' characters,
    which then breaks ``base64.urlsafe_b64decode`` with 'Invalid data').
    Also normalises any standard-base64 characters to the urlsafe alphabet
    used by ``encryptionData.encrypt_key``.
    """
    if not isinstance(value, str):
        return value
    v = value.strip().replace("+", "-").replace("/", "_")
    pad = (-len(v)) % 4
    if pad:
        v += "=" * pad
    return v


def _decrypt_credential(value: str, field_name: str) -> tuple[str, str | None]:
    """
    Attempt to AES-GCM decrypt a credential using the local ENCRYPTION_KEY.
    Returns (plaintext, None) on success, or (original_value, error_msg) on failure.
    The fallback to the original value ensures that if a plaintext credential is
    passed by mistake the MCP call still proceeds, but the error is surfaced.
    """
    # Re-pad the urlsafe-base64 token before decrypting. Trailing '=' characters
    # are frequently stripped in transit, which would otherwise cause decrypt_key
    # to fail with the misleading 'Invalid data' message.
    normalized = _normalize_b64(value)
    plaintext, ok = decrypt_key(normalized)
    if not ok:
        return value, f"Could not decrypt {field_name}: {plaintext}"
    return plaintext, None


def _ensure_sse_url(url: str) -> str:
    """
    Return the MCP server URL, stripping any trailing slash.

    The SECRET_STORE_MCP_URL env var must point to the exact SSE endpoint
    exposed by the Secret Store MCP server. Do not auto-append /sse because
    the actual endpoint path varies per deployment.
    """
    return url.rstrip("/")


def _build_secret_name(registry_type: str, registry_server: str) -> str:
    """Generate a deterministic secret name so updates overwrite the same secret."""
    prefix = os.getenv("AWS_SECRET_NAME_PREFIX", _DEFAULT_PREFIX)
    # AWS Secrets Manager allows / : _ + = . @ -
    safe_server = registry_server.replace("://", "_").replace("/", "_")
    return f"{prefix}{registry_type}/{safe_server}"


def _build_credentials() -> str:
    """
    Build the base64-encoded credentials payload expected by the Secret Store MCP tools.
    The MCP server tools accept a single ``credentials`` argument that is a
    base64-encoded JSON object with keys: access_key, secret_key, region, kms_key_id.
    """
    payload = {
        "access_key": os.getenv("AWS_ACCESS_KEY_ID", ""),
        "secret_key": os.getenv("AWS_SECRET_ACCESS_KEY", ""),
        "region": os.getenv("AWS_REGION", _DEFAULT_REGION),
        "kms_key_id": os.getenv("AWS_KMS_KEY_ID", ""),
    }
    return base64.b64encode(json.dumps(payload).encode()).decode()


def _extract_tool_result(response) -> dict:
    """
    Unwrap the dict payload from whatever fastmcp wraps the tool response in.

    fastmcp >= 2.x returns a ``CallToolResult`` object (with a ``.content``
    list of ``TextContent`` items and a ``.structured_content`` dict).
    Older versions returned a plain list of content items.

    Also handles JSON-RPC error envelopes that the MCP server may return when
    the HTTP transport negotiation fails (e.g. HTTP 406 Not Acceptable).  In
    that case the envelope looks like::

        {"jsonrpc": "2.0", "id": "server-error",
         "error": {"code": -32600, "message": "Not Acceptable: ..."}}

    We normalise these into the same ``{"status_code": int, "message": str}``
    shape that the rest of the code expects so errors surface cleanly.
    """
    raw: str = ""

    # ── CallToolResult (fastmcp >= 2.x) ──────────────────────────────────────
    # Prefer structured_content / data when available — they are already parsed.
    if hasattr(response, "structured_content") and isinstance(response.structured_content, dict):
        return response.structured_content
    if hasattr(response, "data") and isinstance(response.data, dict):
        return response.data
    # Fall back to extracting text from the content list.
    if hasattr(response, "content") and isinstance(response.content, list) and response.content:
        item = response.content[0]
        raw = item.text if hasattr(item, "text") else str(item)
    # ── Legacy: plain list of content items (fastmcp < 2.x) ──────────────────
    elif isinstance(response, list) and response:
        item = response[0]
        raw = item.text if hasattr(item, "text") else str(item)
    elif isinstance(response, dict):
        # Already unwrapped – check for JSON-RPC error shape below.
        parsed = response
        if "error" in parsed and "jsonrpc" in parsed:
            err = parsed["error"]
            return {
                "status_code": 500,
                "message": f"MCP JSON-RPC error ({err.get('code', 'unknown')}): {err.get('message', str(err))}",
            }
        return parsed
    else:
        raw = str(response)

    try:
        parsed = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return {"status_code": 500, "message": raw}

    # Detect a JSON-RPC error envelope before returning.
    if isinstance(parsed, dict) and "error" in parsed and "jsonrpc" in parsed:
        err = parsed["error"]
        # Try to derive a meaningful HTTP status code from the error message.
        msg: str = err.get("message", str(err))
        http_code = 500
        if "406" in msg or "Not Acceptable" in msg:
            http_code = 406
        elif "404" in msg:
            http_code = 404
        elif "401" in msg or "403" in msg:
            http_code = 401
        return {
            "status_code": http_code,
            "message": (
                f"Secret Store MCP transport error – the client could not connect "
                f"to the MCP server (HTTP {http_code}). "
                f"Verify SECRET_STORE_MCP_URL ends with '/sse'. "
                f"Server detail: {msg}"
            ),
        }

    return parsed


async def store_registry_secret(
    registry_server: str,
    registry_type: str,
    username: str,
    password: str,
) -> dict:
    """
    Store registry credentials in AWS Secrets Manager via the Secret Store MCP.

    Calls ``create_secret`` on the MCP server. If the secret already exists
    (status_code 400 / ResourceAlreadyExistsException), falls back to
    ``update_secret`` with replace_all=True.

    Returns
    -------
    dict : {"success": bool, "message": str, "secret_name": str}
    """
    mcp_url = _ensure_sse_url(os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL))
    secret_name = _build_secret_name(registry_type, registry_server)
    credentials = _build_credentials()

    # AWS_KMS_KEY_ID is required for the MCP server to call KMS.
    # When it is not configured in this environment, skip the Secrets Manager
    # store gracefully so the database save is still treated as a full success.
    if not os.getenv("AWS_KMS_KEY_ID", "").strip():
        logger.warning(
            "AWS_KMS_KEY_ID is not set; skipping AWS Secrets Manager store for %s.",
            secret_name,
        )
        return {
            "success": True,
            "message": "Skipped: AWS_KMS_KEY_ID is not configured in this environment.",
            "secret_name": secret_name,
        }

    # The credentials have already been decrypted by the GraphQL mutation layer 
    # before validation, so they arrive here as plaintext.
    key_pairs = {
        "registry_server": registry_server,
        "registry_type": registry_type,
        "username": username,
        "password": password,
    }

    try:
        async with Client(mcp_url) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "create_secret",
                    {"credentials": credentials, "name": secret_name, "key_pairs": key_pairs},
                )
            )

            # Secret already exists — update it instead.
            if result.get("status_code") == 400 and "AlreadyExists" in result.get("message", ""):
                logger.info("Secret already exists, updating: %s", secret_name)
                result = _extract_tool_result(
                    await client.call_tool(
                        "update_secret",
                        {
                            "credentials": credentials,
                            "name": secret_name,
                            "updates": key_pairs,
                            "replace_all": True,
                        },
                    )
                )

        if result.get("status_code") == 200:
            logger.info("Stored secret via Secret Store MCP: %s", secret_name)
            return {"success": True, "message": "Stored in AWS Secrets Manager via MCP.", "secret_name": secret_name}

        err = result.get("message", "Unknown error from Secret Store MCP")
        logger.error("Secret Store MCP store failed: %s", err)
        return {"success": False, "message": err, "secret_name": secret_name}

    except Exception as e:
        err = f"Failed to store secret via Secret Store MCP: {e}"
        logger.exception(err)
        return {"success": False, "message": err, "secret_name": secret_name}


async def retrieve_registry_secret(
    registry_server: str,
    registry_type: str,
) -> dict:
    """
    Retrieve registry credentials from AWS Secrets Manager via the Secret Store MCP.

    Calls ``fetch_secrets`` on the MCP server; KMS decryption is handled by the MCP layer.

    Returns
    -------
    dict : {
        "success": bool,
        "message": str,
        "secret_name": str,
        "data": dict | None   # decrypted key-value pairs when success=True
    }
    """
    mcp_url = _ensure_sse_url(os.getenv("SECRET_STORE_MCP_URL", _DEFAULT_MCP_URL))
    secret_name = _build_secret_name(registry_type, registry_server)
    credentials = _build_credentials()

    try:
        async with Client(mcp_url) as client:
            result = _extract_tool_result(
                await client.call_tool(
                    "fetch_secrets",
                    {"credentials": credentials, "name": secret_name},
                )
            )

        if result.get("status_code") == 200:
            logger.info("Retrieved secret via Secret Store MCP: %s", secret_name)
            return {
                "success": True,
                "message": "Secret retrieved from AWS Secrets Manager via MCP.",
                "secret_name": secret_name,
                "data": result.get("data"),
            }

        err = result.get("message", "Unknown error from Secret Store MCP")
        logger.error("Secret Store MCP retrieve failed: %s", err)
        return {"success": False, "message": err, "secret_name": secret_name, "data": None}

    except Exception as e:
        err = f"Failed to retrieve secret via Secret Store MCP: {e}"
        logger.exception(err)
        return {"success": False, "message": err, "secret_name": secret_name, "data": None}
