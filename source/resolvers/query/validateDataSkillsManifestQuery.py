import json

from services.dataSkillsManifestValidationService import (
    validate_manifest_against_dataskills_service
)


class ValidateDataSkillsManifestResponse:
    def __init__(self, status_code, status_message, data):
        self.data = data
        self.statusCode = status_code
        self.statusMessage = status_message


async def load_json_file(uploaded_file, field_name):
    if not uploaded_file:
        raise Exception(f"{field_name} is required")

    try:
        content = await uploaded_file.read()

        if not content:
            raise Exception(f"{field_name} is empty")

        text = content.decode("utf-8")
        parsed_json = json.loads(text)

        if not isinstance(parsed_json, dict):
            raise Exception(f"{field_name} must contain a JSON object")

        return parsed_json

    except json.JSONDecodeError as e:
        raise Exception(
            f"Invalid JSON in {field_name}. "
            f"Line {e.lineno}, Column {e.colno}: {e.msg}"
        )

    except UnicodeDecodeError:
        raise Exception(f"Unable to decode {field_name}. File must be UTF-8 JSON")


async def load_dataskills_file(uploaded_file, field_name):
    if not uploaded_file:
        raise Exception(f"{field_name} is required")

    try:
        content = await uploaded_file.read()

        if not content:
            raise Exception(f"{field_name} is empty")

        text = content.decode("utf-8")

        if not text.strip():
            raise Exception(f"{field_name} is empty")

        return text

    except UnicodeDecodeError:
        raise Exception(
            f"Unable to decode {field_name}. File must be UTF-8 markdown/text"
        )


async def validate_dataskills_manifest(parent, info, manifestFile, dataskillsFile):
    try:
        manifest = await load_json_file(manifestFile, "manifestFile")

        dataskills_content = await load_dataskills_file(
            dataskillsFile,
            "dataskillsFile"
        )

        result = await validate_manifest_against_dataskills_service(
            manifest=manifest,
            dataskills_content=dataskills_content
        )

        findings = result.get("findings") or []

        has_blocker = any(
            finding.get("severity") == "BLOCKER"
            for finding in findings
            if isinstance(finding, dict)
        )

        status_code = 400 if has_blocker else 200

        return ValidateDataSkillsManifestResponse(
            status_code=status_code,
            status_message=(
                "DataSkills manifest validation completed successfully"
                if status_code == 200
                else "DataSkills manifest validation completed with blocker issues"
            ),
            data={
                "outcome": result.get("outcome"),
                "summary": result.get("summary"),
                "findings": findings,
                "inferences": result.get("inferences"),
                "riskLevel": result.get("risk_level"),
                "manifestName": manifest.get("name"),
                "assetType": manifest.get("assetType"),
            }
        )

    except Exception as e:
        fallback_result = {
            "outcome": "REJECTED",
            "summary": "DataSkills manifest validation could not be completed.",
            "risk_level": "UNKNOWN",
            "findings": [
                {
                    "severity": "BLOCKER",
                    "checkId": "SYSTEM",
                    "fieldPath": "$",
                    "message": str(e),
                    "suggestedFix": (
                        "Upload a valid JSON manifestFile and a valid UTF-8 dataskillsFile."
                    )
                }
            ],
            "inferences": None,
        }

        return ValidateDataSkillsManifestResponse(
            status_code=400,
            status_message="DataSkills manifest validation failed",
            data={
                "outcome": fallback_result.get("outcome"),
                "summary": fallback_result.get("summary"),
                "findings": fallback_result.get("findings"),
                "inferences": fallback_result.get("inferences"),
                "riskLevel": fallback_result.get("risk_level"),
                "manifestName": None,
                "assetType": None,
            }
        )
