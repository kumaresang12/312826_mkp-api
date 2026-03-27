from datetime import datetime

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