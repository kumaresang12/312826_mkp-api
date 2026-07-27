from datetime import datetime
import base64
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


def catalog_policies_manifest_update(manifest: dict, updates: dict) -> dict:
    uploaded_file_path = updates.get("file_path")
    policy_type = (updates.get("policy_type") or "").strip()
    file_name = (updates.get("file_name") or "").strip()

    if not uploaded_file_path or not policy_type or not file_name:
        return manifest

    section = policy_type
    key = file_name.rsplit(".", 1)[0]

    if not section or not key:
        return manifest

    catalog_policies = manifest.get("catalogPolicies")
    if not isinstance(catalog_policies, dict):
        return manifest

    section_data = catalog_policies.get(section)
    if not isinstance(section_data, dict):
        return manifest

    existing_value = section_data.get(key)
    if isinstance(existing_value, list):
        for idx, value in enumerate(existing_value):
            if value in (None, "", "NA"):
                existing_value[idx] = uploaded_file_path
                break
        else:
            existing_value.append(uploaded_file_path)
    else:
        section_data[key] = uploaded_file_path

    return manifest


def wiki_manifest_update(manifest: dict, updates: dict) -> dict:
    """
    Update catalogPolicies.documentation.wiki with uploaded wiki file path.
    """
    uploaded_file_path = updates.get("file_path")

    if not uploaded_file_path:
        return manifest

    catalog_policies = manifest.setdefault("catalogPolicies", {})
    documentation = catalog_policies.setdefault("documentation", {})
    documentation["wiki"] = uploaded_file_path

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


def decode_configmap_values(encoded_values: dict | None) -> dict:
    if not isinstance(encoded_values, dict):
        return {}

    decoded = {}
    for key, value in encoded_values.items():
        if not isinstance(value, str):
            decoded[key] = value
            continue

        try:
            decoded[key] = base64.b64decode(value).decode("utf-8")
        except Exception:
            decoded[key] = value

    return decoded
