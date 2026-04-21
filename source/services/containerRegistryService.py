import os
import json
import logging
from fastmcp import Client
from services.encryption.encryptionData import decrypt_key

logger = logging.getLogger(__name__)

# The Kubernetes Service DNS for the registry-tester MCP pod.
# Override via REGISTRY_TESTER_MCP_URL env-var for other environments.
REGISTRY_TESTER_MCP_URL = os.getenv(
    "REGISTRY_TESTER_MCP_URL",
    "http://registry-tester-mcp:8000/sse"
)


def _decrypt_credential(value: str, field_name: str) -> str:
    """
    Decrypt an AES-GCM encrypted credential produced by encryptionData.encrypt_key().
    The encrypted value is URL-safe base64(nonce[12] + ciphertext).
    Raises ValueError with a clear message if decryption fails.
    """
    plaintext, ok = decrypt_key(value)
    if not ok:
        raise ValueError(f"Failed to decrypt {field_name}: {plaintext}")
    return plaintext


def _normalize_image_name(registry_server: str, image_name: str) -> str:
    """
    Strip the registry-server prefix from image_name when the React UI
    already includes it (e.g. 'my-registry.com/org/repo').

    server.py constructs:  full_path = registry_server + '/' + image_name
    If image_name already starts with registry_server the path becomes:
        my-registry.com/my-registry.com/org/repo  <- wrong
    Stripping the prefix fixes this:
        my-registry.com/org/repo                  <- correct
    """
    prefix = registry_server.rstrip("/") + "/"
    if image_name.startswith(prefix):
        return image_name[len(prefix):]
    return image_name


def _extract_text(result) -> str:
    """
    Extract the plain-text string from an MCP tool call response.

    fastmcp 2.x: call_tool() returns a CallToolResult object whose
    .content attribute is a list of TextContent items (each has .text).

    Older / fallback: a bare list of TextContent objects.
    """
    # fastmcp 2.x - CallToolResult object
    if hasattr(result, "content"):
        content = result.content
        if isinstance(content, list) and content:
            first = content[0]
            if hasattr(first, "text"):
                return first.text
            if isinstance(first, dict):
                return first.get("text", str(first))

    # Fallback - bare list of TextContent objects
    if isinstance(result, list) and result:
        first = result[0]
        if hasattr(first, "text"):
            return first.text
        if isinstance(first, dict):
            return first.get("text", str(first))

    return str(result)


async def call_test_registry_connectivity(
    registry_server: str,
    username: str,
    password: str,
) -> str:
    """Calls the test_registry_connectivity tool on the MCP server."""
    plain_username = _decrypt_credential(username, "username")
    plain_password = _decrypt_credential(password, "password")
    logger.info("MCP call: test_registry_connectivity -> %s", registry_server)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_registry_connectivity",
            {
                "registry_server": registry_server,
                "username": plain_username,
                "password": plain_password,
            },
        )
        return _extract_text(result)


async def call_test_image_pull(
    registry_server: str,
    username: str,
    password: str,
    image_name: str,
    image_tag: str,
) -> str:
    """Calls the test_image_pull tool on the MCP server."""
    plain_username = _decrypt_credential(username, "username")
    plain_password = _decrypt_credential(password, "password")
    clean_image_name = _normalize_image_name(registry_server, image_name)
    logger.info("MCP call: test_image_pull -> %s/%s:%s", registry_server, clean_image_name, image_tag)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_image_pull",
            {
                "registry_server": registry_server,
                "username": plain_username,
                "password": plain_password,
                "image_name": clean_image_name,
                "image_tag": image_tag,
            },
        )
        return _extract_text(result)


async def call_test_image_push(
    registry_server: str,
    username: str,
    password: str,
    image_name: str,
    image_tag: str,
) -> str:
    """Calls the test_image_push tool on the MCP server."""
    plain_username = _decrypt_credential(username, "username")
    plain_password = _decrypt_credential(password, "password")
    clean_image_name = _normalize_image_name(registry_server, image_name)
    logger.info("MCP call: test_image_push -> %s/%s:%s", registry_server, clean_image_name, image_tag)
    async with Client(REGISTRY_TESTER_MCP_URL) as client:
        result = await client.call_tool(
            "test_image_push",
            {
                "registry_server": registry_server,
                "username": plain_username,
                "password": plain_password,
                "image_name": clean_image_name,
                "image_tag": image_tag,
            },
        )
        return _extract_text(result)


async def save_registry_config(
    db_pool,
    registry_server: str,
    encrypted_username: str,
    encrypted_password: str,
) -> None:
    """
    Upserts the container-registry credentials into neump.app_configurations.

    Row shape (mirrors the existing DB convention):
        config_type  = 'container registry'
        config_name  = <registry_server>   e.g. 'my-registry.example.com'
        config_data  = JSON string:
                       {"registry_username": "<AES-GCM b64>",
                        "registry_password": "<AES-GCM b64>"}
        is_active    = TRUE

    Credentials are stored in their already-encrypted form as received from
    the React UI - no plain-text values are ever written to the database.
    An existing row for the same config_type + config_name is updated;
    otherwise a new row is inserted.
    """
    config_data = json.dumps({
        "registry_username": encrypted_username,
        "registry_password": encrypted_password,
    })

    async with db_pool.acquire() as conn:
        existing = await conn.fetchrow(
            """
            SELECT id
            FROM   neump.app_configurations
            WHERE  config_type = $1
            AND    config_name = $2
            """,
            "container registry",
            registry_server,
        )

        if existing:
            await conn.execute(
                """
                UPDATE neump.app_configurations
                SET    config_data = $1,
                       is_active   = TRUE,
                       updated_at  = NOW()
                WHERE  id = $2
                """,
                config_data,
                existing["id"],
            )
            logger.info("Updated container registry config for: %s", registry_server)
        else:
            await conn.execute(
                """
                INSERT INTO neump.app_configurations
                    (config_type, config_name, config_data, is_active, created_at, updated_at)
                VALUES
                    ($1, $2, $3, TRUE, NOW(), NOW())
                """,
                "container registry",
                registry_server,
                config_data,
            )
            logger.info("Inserted container registry config for: %s", registry_server)