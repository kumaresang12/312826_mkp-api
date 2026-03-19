# agentValidatorService.py
import requests
import os
import base64
from kubernetes import client, config
from kubernetes.client.rest import ApiException


def fetch_secret(secret_name):
    """
    Fetch username/password from Kubernetes Secret
    """
    namespace = os.getenv("AGENT_SECRET_NAMESPACE", "ethan")

    try:
        config.load_incluster_config()
    except Exception:
        config.load_kube_config()

    v1 = client.CoreV1Api()

    try:
        secret = v1.read_namespaced_secret(secret_name, namespace)
    except ApiException as e:
        raise Exception(f"Failed to fetch Kubernetes secret '{secret_name}': {str(e)}")

    try:
        username = base64.b64decode(secret.data["username"]).decode()
        password = base64.b64decode(secret.data["password"]).decode()
    except Exception:
        raise Exception(f"Secret '{secret_name}' does not contain valid username/password")

    return username, password


def get_jwt_token(manifest):
    """
    Fetch access token from token endpoint using secret credentials
    """
    authentication = manifest.get("authentication")

    if not authentication:
        return None

    auth_type = authentication.get("type")
    if auth_type not in ["jwt", "bearer-token"]:
        return None

    token_endpoint = authentication.get("tokenEndpoint")
    if not token_endpoint:
        raise Exception("authentication.tokenEndpoint is missing in manifest")

    base_url = manifest.get("externalEndpoint", {}).get("url")
    if not token_endpoint.startswith("http"):
        if not base_url:
            raise Exception("externalEndpoint.url is required to construct token endpoint")
        token_endpoint = f"{base_url}{token_endpoint}"

    secret_ref = authentication.get("secretRef")
    if not secret_ref:
        raise Exception("authentication.secretRef is missing in manifest")

    username, password = fetch_secret(secret_ref)

    payload = {
        "username": username,
        "password": password,
        "grant_type": "password"
    }

    headers = {"Content-Type": "application/x-www-form-urlencoded"}

    try:
        response = requests.post(
            token_endpoint,
            data=payload,
            headers=headers,
            timeout=10
        )
        response.raise_for_status()
    except requests.exceptions.RequestException as e:
        raise Exception(f"Failed to obtain JWT token: {str(e)}")

    token = response.json().get("access_token")

    if not token:
        raise Exception("Token endpoint response did not contain access_token")

    return token


def validate_agent_service(manifest):
    """
    Validate agent manifest and test endpoints
    """

    errors = []
    warnings = []

    try:
        metadata = manifest["metadata"]
        external = manifest["externalEndpoint"]
        entrypoints = manifest["entrypoints"]
    except KeyError as e:
        raise Exception(f"Required manifest field missing: {str(e)}")

    agent_name = metadata.get("name")
    if not agent_name:
        raise Exception("metadata.name is required")

    base_url = external.get("url")
    if not base_url:
        raise Exception("externalEndpoint.url is required")

    chat_route = entrypoints.get("route")
    if not chat_route:
        raise Exception("entrypoints.route is required")

    health_route = entrypoints.get("healthRoute")

    input_prompt = manifest.get("inputPrompt", {})
    chat_test = input_prompt.get("chatTest", {})
    payload = chat_test.get("requestBody")

    if not payload or "message" not in payload:
        raise Exception("inputPrompt.chatTest.requestBody.message is required")

    chat_url = f"{base_url}{chat_route}"
    health_url = f"{base_url}{health_route}" if health_route else None

    headers = {}

    try:
        token = get_jwt_token(manifest)
        if token:
            headers["Authorization"] = f"Bearer {token}"
    except Exception as e:
        warnings.append(str(e))

    health_status = None
    if health_url:
        try:
            resp = requests.get(health_url, headers=headers, timeout=5)
            health_status = resp.status_code
        except requests.exceptions.RequestException as e:
            warnings.append(f"Health endpoint unreachable: {str(e)}")

    try:
        chat_resp = requests.post(
            chat_url,
            params={"input": payload.get("message")},
            headers=headers,
            timeout=10
        )

        chat_status = chat_resp.status_code

        try:
            chat_body = chat_resp.json()
        except Exception:
            chat_body = chat_resp.text

    except requests.exceptions.RequestException as e:
        raise Exception(f"Chat endpoint unreachable: {str(e)}")

    return {
        "valid_manifest": True,
        "errors": errors,
        "warnings": warnings,
        "agent_name": agent_name,
        "health_status": health_status,
        "chat_status": chat_status,
        "chat_response": chat_body
    }
