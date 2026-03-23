# agentValidatorService.py
import requests
import os
import base64
from kubernetes import client, config
from kubernetes.client.rest import ApiException


def fetch_secret(secret_name):
    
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

def get_jwt_token(manifest, authentication):

    if not authentication:
        return None

    auth_type = authentication.get("type")

    if auth_type not in ["jwt", "bearer-token"]:
        return None

    token_endpoint = authentication.get("tokenEndpoint")
    if not token_endpoint:
        raise Exception("authentication.tokenEndpoint is missing")

    base_url = manifest.get("serviceEndpoint", {}).get("baseUrl")

    if not token_endpoint.startswith("http"):
        if not base_url:
            raise Exception("serviceEndpoint.baseUrl is required to construct token endpoint")
        token_endpoint = f"{base_url}{token_endpoint}"

    secret_ref = authentication.get("secretRef")
    if not secret_ref:
        raise Exception("authentication.secretRef is missing")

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

    errors = []
    warnings = []

    contribution_type = manifest.get("contributionType")

    if contribution_type != "Deployed":
        raise Exception("Only Deployed agents are supported")

    agent_name = manifest.get("stepName")

    if not agent_name:
        raise Exception("stepName is required")

    deployment = manifest.get("deployment", {})

    base_url = deployment.get("service_endpoint", {}).get("base_url")

    if not base_url:
        raise Exception("deployment.service_endpoint.base_url is required")

    route = deployment.get("invocation_endpoint", {}).get("route")

    if route and not route.startswith("/"):
        route = "/" + route

    full_url = f"{base_url.rstrip('/')}{route}" if route else None

    has_ui_raw = deployment.get("hasUI", {}).get("enabled", False)
    has_ui_enabled = str(has_ui_raw).lower() == "true"

    headers = {}
    chat_status = None
    chat_body = None
    health_status = None

    if has_ui_enabled:

        try:
            resp = requests.get(full_url, timeout=10)

            chat_status = resp.status_code

            if 200 <= chat_status < 400:

                return {
                    "valid_manifest": True,
                    "errors": errors,
                    "warnings": warnings,
                    "agent_name": agent_name,
                    "agent_mode": "UI",
                    "health_status": None,
                    "chat_status": chat_status,
                    "chat_response": "UI reachable"
                }

        except Exception as e:
            print(f"[ERROR] UI call failed: {e}")
            warnings.append(str(e))

    else:
        config_block = deployment.get("hasUI", {}).get("config", {})

        authentication = config_block.get("authentication")

        input_prompt = manifest.get("input_output", {}).get("input", {}).get("input_prompt", {})
        chat_test = input_prompt.get("chat_test", {})

        payload = chat_test.get("request_body")

        if not payload or "message" not in payload:
            raise Exception("message is required in request_body")

        if authentication:
            try:
                token = get_jwt_token(base_url, authentication)
                headers["Authorization"] = f"Bearer {token}"
            except Exception as e:
                warnings.append(str(e))

        try:
            chat_resp = requests.post(
                full_url,
                params={"input": payload.get("message")}, 
                headers=headers,
                timeout=10
            )

            chat_status = chat_resp.status_code

            try:
                chat_body = chat_resp.json()
            except Exception:
                chat_body = chat_resp.text


        except Exception as e:
            raise Exception(f"Chat endpoint failed: {str(e)}")

    health_path = deployment.get("health", {}).get("readiness", {}).get("path")

    if health_path and not has_ui_enabled:
        if not health_path.startswith("/"):
            health_path = "/" + health_path

        health_url = f"{base_url.rstrip('/')}{health_path}"

        try:
            resp = requests.get(health_url, headers=headers, timeout=5)
            health_status = resp.status_code
        except Exception as e:
            warnings.append(str(e))

    return {
        "valid_manifest": True,
        "errors": errors,
        "warnings": warnings,
        "agent_name": agent_name,
        "agent_mode": "UI" if has_ui_enabled else "No UI",
        "health_status": health_status,
        "chat_status": chat_status,
        "chat_response": chat_body
    }
