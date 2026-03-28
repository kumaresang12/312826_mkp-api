from datetime import datetime
from urllib.parse import urlsplit
from services.contributeService import _normalize_manifest_payload


def compliance_check_status_update(manifest: dict, updates: dict) -> dict:
    validations = manifest.setdefault("validations", {})
    compliance_checks = validations.setdefault("complianceChecks", [])

    validator_name = updates.get("validator_name")
    validator_status = updates.get("status")
    audit_date = updates.get("last_audit") or datetime.now().strftime("%Y-%m-%d")

    for check in compliance_checks:
        if check.get("name") == validator_name:
            check["status"] = validator_status
            check["last_audit"] = audit_date
            return manifest

    compliance_checks.append(
        {
            "name": validator_name,
            "status": validator_status,
            "last_audit": audit_date,
        }
    )

    return manifest


def extract_activation_manifest_details(manifest_raw) -> dict:
    manifest = _normalize_manifest_payload(manifest_raw)

    runtime = manifest.get("runtime") if isinstance(manifest, dict) else {}
    deployment = manifest.get("deployment") if isinstance(manifest, dict) else {}
    environment = manifest.get("environment") if isinstance(manifest, dict) else {}

    runtime_image = (runtime or {}).get("image") or {}
    service_endpoint = (deployment or {}).get("service_endpoint") or {}
    has_ui = ((deployment or {}).get("hasUI") or {}).get("enabled", False)

    runtime_name = (runtime or {}).get("runtime_name")
    image = runtime_image.get("ref")
    base_url = service_endpoint.get("base_url")
    protocol = service_endpoint.get("protocol")
    port = service_endpoint.get("port")
    configmap_values = (environment or {}).get("configmap_values", {})
    if not isinstance(configmap_values, dict):
        configmap_values = {}

    dns = None
    ingress_path = None
    invoke_path = None

    if isinstance(base_url, str) and base_url.strip():
        normalized_base_url = base_url.strip()
        parsed = urlsplit(normalized_base_url if "://" in normalized_base_url else f"https://{normalized_base_url}")

        dns = parsed.netloc or None

        path_parts = [p for p in parsed.path.split("/") if p]
        if path_parts:
            ingress_path = path_parts[0]
        if len(path_parts) > 1:
            invoke_path = "/".join(path_parts[1:])

    return {
        "image": image,
        "runtime_name": runtime_name,
        "base_url": base_url,
        "protocol": protocol,
        "port": port,
        "dns": dns,
        "ingress_path": ingress_path,
        "invoke_path": invoke_path,
        "configmap_values": configmap_values,
        "has_ui": has_ui,
    }
