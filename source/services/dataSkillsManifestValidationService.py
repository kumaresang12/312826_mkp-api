import json
import copy
import re
import os

from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage

from connector.database.postgresConnector import (
    get_db_pool,
    DBConnectionError
)

from services.appConfigServicegraphql import (
    get_config_by_type_and_name
)


DATASKILLS_FILE_PATH = os.getenv(
    "DATASKILLS_FILE_PATH",
    "/app/config/dataskills/dataassetvalidationskills.md"
)


KNOWN_DATA_PRODUCT_TOP_LEVEL_KEYS = {
    "assetType",
    "contributionType",
    "name",
    "description",
    "dataProductType",
    "valueProposition",
    "refresh",
    "version",
    "publisher",
    "license",
    "lastUpdated",
    "domain",
    "department",
    "classification",
    "audience",
    "schema",
    "governance",
}


SENSITIVE_KEYS = {
    "token",
    "access_token",
    "refresh_token",
    "id_token",
    "client_secret",
    "client_id",
    "password",
    "api_key",
    "apikey",
    "authorization",
    "secret",
    "headers",
    "scm_auth",
}


URL_KEYS = {
    "base_url",
    "url",
    "endpoint",
    "token_endpoint",
    "agentcard_endpoint",
}


def load_dataskills_content():
    if not os.path.exists(DATASKILLS_FILE_PATH):
        raise Exception(
            f"DataSkills file not found at path: {DATASKILLS_FILE_PATH}"
        )

    with open(DATASKILLS_FILE_PATH, "r", encoding="utf-8") as file:
        content = file.read()

    if not content.strip():
        raise Exception("DataSkills file is empty")

    return content


async def fetch_dataskills_llm_config():
    db_pool = await get_db_pool()

    if isinstance(db_pool, DBConnectionError) or hasattr(db_pool, "error"):
        raise Exception(str(getattr(db_pool, "error", db_pool)))

    llm_config = await get_config_by_type_and_name(
        db_pool,
        "LLM",
        "AZUREOPENAI"
    )

    if not llm_config:
        raise Exception(
            "Azure OpenAI configuration not found in the configuration store."
        )

    return llm_config


def initialize_dataskills_llm(llm_config):
    config_data = llm_config.get("config_data") or {}
    secret_data = llm_config.get("secret_data") or {}

    endpoint = config_data.get("endpoint")
    deployment_name = config_data.get("model")
    api_version = config_data.get("version") or "2024-02-15-preview"
    api_key = secret_data.get("token")

    if not endpoint or not api_key or not deployment_name:
        raise Exception("Missing Azure OpenAI credentials")

    return AzureChatOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        azure_deployment=deployment_name,
        api_version=api_version,
        temperature=0
    )


def scrub_manifest_for_dataskills_llm(value):
    if isinstance(value, dict):
        scrubbed = {}

        for key, item in value.items():
            key_lower = str(key).lower()

            if key_lower in SENSITIVE_KEYS:
                scrubbed[key] = "[REDACTED]"
            elif key_lower in URL_KEYS:
                scrubbed[key] = "[REDACTED_URL]"
            else:
                scrubbed[key] = scrub_manifest_for_dataskills_llm(item)

        return scrubbed

    if isinstance(value, list):
        return [
            scrub_manifest_for_dataskills_llm(item)
            for item in value
        ]

    if isinstance(value, str):
        value = re.sub(
            r"https?://[^\s\"']+",
            "[REDACTED_URL]",
            value
        )

        value = re.sub(
            r"(?i)\b(bearer\s+)?[a-z0-9_\-]{20,}\b",
            "[REDACTED_SECRET]",
            value
        )

        return value

    return value


def is_empty_value(value):
    if value is None:
        return True

    if isinstance(value, str) and not value.strip():
        return True

    if isinstance(value, list):
        if len(value) == 0:
            return True

        return all(is_empty_value(item) for item in value)

    if isinstance(value, dict) and len(value) == 0:
        return True

    return False


def make_finding(severity, check_id, field_path, message, suggested_fix=None):
    return {
        "severity": severity,
        "checkId": check_id,
        "fieldPath": field_path,
        "message": message,
        "suggestedFix": suggested_fix,
    }


def normalize_finding(finding):
    return {
        "severity": finding.get("severity"),
        "checkId": finding.get("checkId") or finding.get("check_id"),
        "fieldPath": finding.get("fieldPath") or finding.get("field_path"),
        "message": finding.get("message"),
        "suggestedFix": finding.get("suggestedFix") or finding.get("suggested_fix"),
    }


def strict_manifest_schema_precheck(manifest):
    findings = []

    if not isinstance(manifest, dict):
        return [
            make_finding(
                "BLOCKER",
                "B1",
                "$",
                "Manifest must be a valid JSON object.",
                "Upload a valid JSON object manifest."
            )
        ]

    required_root_fields = [
        "assetType",
        "name",
        "description",
        "dataProductType",
        "refresh",
        "domain",
        "department",
        "classification",
        "schema",
        "audience",
        "governance",
    ]

    for field in required_root_fields:
        if field not in manifest:
            findings.append(
                make_finding(
                    "BLOCKER",
                    "B3",
                    field,
                    f"{field} is required at root level.",
                    f"Add root-level field {field}."
                )
            )

    if manifest.get("assetType") != "data-product":
        findings.append(
            make_finding(
                "BLOCKER",
                "B2",
                "assetType",
                "assetType must equal data-product.",
                "Set assetType to data-product."
            )
        )

    if manifest.get("contributionType") != "Data-Product":
        findings.append(
            make_finding(
                "WARNING",
                "B4",
                "contributionType",
                "contributionType should equal Data-Product.",
                "Set contributionType to Data-Product."
            )
        )

    unexpected_keys = [
        key for key in manifest.keys()
        if key not in KNOWN_DATA_PRODUCT_TOP_LEVEL_KEYS
    ]

    for key in unexpected_keys:
        findings.append(
            make_finding(
                "INFO",
                "I1",
                key,
                f"Unexpected top-level key found: {key}.",
                "Remove this key if it is not part of the approved manifest schema."
            )
        )

    if is_empty_value(manifest.get("name")):
        findings.append(
            make_finding(
                "BLOCKER",
                "B5",
                "name",
                "name must be non-empty.",
                "Provide a valid data product name."
            )
        )

    if is_empty_value(manifest.get("description")):
        findings.append(
            make_finding(
                "BLOCKER",
                "B6",
                "description",
                "description must be non-empty.",
                "Provide a valid data product description."
            )
        )

    data_product_type = manifest.get("dataProductType")

    if is_empty_value(data_product_type):
        findings.append(
            make_finding(
                "BLOCKER",
                "B7",
                "dataProductType",
                "dataProductType must be non-empty.",
                "Set dataProductType to Source, Consumption, or Aggregate."
            )
        )

    elif data_product_type not in ["Source", "Consumption", "Aggregate"]:
        findings.append(
            make_finding(
                "BLOCKER",
                "B7",
                "dataProductType",
                "dataProductType must be one of Source, Consumption, Aggregate.",
                "Use Source, Consumption, or Aggregate."
            )
        )

    refresh = manifest.get("refresh")

    if not isinstance(refresh, dict):
        findings.append(
            make_finding(
                "BLOCKER",
                "B3",
                "refresh",
                "refresh must be present as an object.",
                "Add refresh.frequency and refresh.customFrequency."
            )
        )
    else:
        if refresh.get("frequency") == "Custom" and is_empty_value(
            refresh.get("customFrequency")
        ):
            findings.append(
                make_finding(
                    "BLOCKER",
                    "B8",
                    "refresh.customFrequency",
                    "customFrequency is required when refresh.frequency is Custom.",
                    "Provide refresh.customFrequency or choose a non-Custom frequency."
                )
            )

    schema = manifest.get("schema")

    if not isinstance(schema, dict):
        findings.append(
            make_finding(
                "WARNING",
                "W33",
                "schema",
                "schema section must be an object.",
                "Add schema.dataElements, schema.dataQualityRules, schema.lineage, and schema.metrics as arrays."
            )
        )
    else:
        for key in ["dataElements", "dataQualityRules", "lineage", "metrics"]:
            if key not in schema or not isinstance(schema.get(key), list):
                findings.append(
                    make_finding(
                        "WARNING",
                        "W33",
                        f"schema.{key}",
                        f"schema.{key} must be present as an array.",
                        f"Add schema.{key} as an array."
                    )
                )

    governance = manifest.get("governance")

    if not isinstance(governance, dict):
        findings.append(
            make_finding(
                "BLOCKER",
                "B3",
                "governance",
                "governance section is required.",
                "Add governance object."
            )
        )
    else:
        owner_fields = [
            governance.get("dataProductOwnerEnterpriseId"),
            governance.get("dataOwnerEnterpriseId"),
            governance.get("dataStewardEnterpriseId"),
        ]

        if all(is_empty_value(value) for value in owner_fields):
            findings.append(
                make_finding(
                    "BLOCKER",
                    "B25",
                    "governance",
                    "At least one ownership enterprise ID is required.",
                    "Populate at least one owner, data owner, or data steward enterprise ID."
                )
            )

        credentialed = governance.get("credentialed")

        if credentialed not in ["Yes", "No"]:
            findings.append(
                make_finding(
                    "BLOCKER",
                    "B26",
                    "governance.credentialed",
                    "governance.credentialed must be Yes or No.",
                    "Set governance.credentialed to Yes or No."
                )
            )

        sensitive_values = governance.get("sensitiveDataTypes")

        if isinstance(sensitive_values, list):
            has_pii = any(
                isinstance(value, str) and "pii" in value.lower()
                for value in sensitive_values
            )

            if has_pii and credentialed != "Yes":
                findings.append(
                    make_finding(
                        "BLOCKER",
                        "B27",
                        "governance.credentialed",
                        "Sensitive data requires governance.credentialed to be Yes.",
                        "Set governance.credentialed to Yes or remove incorrect sensitive data classification."
                    )
                )

    return findings


def build_outcome(findings):
    has_blocker = any(
        finding.get("severity") == "BLOCKER"
        for finding in findings
    )

    has_warning = any(
        finding.get("severity") == "WARNING"
        for finding in findings
    )

    if has_blocker:
        return "REJECTED"

    if has_warning:
        return "APPROVED WITH WARNINGS"

    return "APPROVED"


def strip_markdown_code_fence(content):
    if not isinstance(content, str):
        return content

    content = content.strip()

    if content.startswith("```json"):
        content = content[7:]
    elif content.startswith("```"):
        content = content[3:]

    if content.endswith("```"):
        content = content[:-3]

    return content.strip()


async def validate_manifest_against_dataskills_service(manifest):
    phase1_findings = strict_manifest_schema_precheck(manifest)

    try:
        dataskills_content = load_dataskills_content()

        llm_config = await fetch_dataskills_llm_config()
        llm = initialize_dataskills_llm(llm_config)

        safe_manifest = scrub_manifest_for_dataskills_llm(
            copy.deepcopy(manifest)
        )

        prompt = f"""
You are an expert Data Product Manifest validation agent.

Validate the uploaded JSON manifest against the bundled DataSkills markdown rules.

The DataSkills rules are authoritative.
Apply every rule from the DataSkills content.
Report all findings in one pass.
Do not stop after the first issue.

Some deterministic Phase 1 validations were already performed in code.
Do not duplicate the exact same finding if it is already listed below.
Continue with deeper DataSkills validation, schema consistency, nested validation,
cross-field validation, governance consistency, PII consistency, audience/usecase validation,
and quality checks.

Existing Phase 1 findings:
{json.dumps(phase1_findings, indent=2)}

The manifest has been sanitized before being sent to you:
- secrets are replaced with [REDACTED]
- URLs are replaced with [REDACTED_URL]
- long token-like values are replaced with [REDACTED_SECRET]

Important validation instructions:
- Strictly validate the manifest JSON schema.
- Validate required root-level sections.
- Validate nested objects and arrays.
- Treat empty strings, null values, empty arrays, empty objects, and arrays containing only empty strings as empty.
- Validate all schema fields strongly.
- Validate audience.usecases[].description using W26a if missing or empty.
- Validate cross-field consistency.
- Boolean fields must be real JSON booleans true/false, not strings.
- Use the exact severity from DataSkills: BLOCKER, WARNING, or INFO.
- Use the check id from DataSkills whenever available.
- Do not invent findings that are not supported by the DataSkills rules.
- Return STRICT JSON only.
- Do not return markdown.
- Do not include explanations outside JSON.

DataSkills markdown rules:
{dataskills_content}

Return exactly this JSON shape:

{{
  "summary": "One-line validation summary",
  "risk_level": "LOW|MEDIUM|HIGH",
  "findings": [
    {{
      "severity": "BLOCKER|WARNING|INFO",
      "checkId": "Rule/check id such as B1, W33, I10",
      "fieldPath": "JSON field path such as schema.dataElements[0].businessTerm",
      "message": "Clear validation issue",
      "suggestedFix": "Clear suggested fix"
    }}
  ],
  "inferences": "Mention assumptions and confidence, or None"
}}

Manifest JSON:
{json.dumps(safe_manifest, indent=2)}
"""

        response = await llm.ainvoke([
            HumanMessage(content=prompt)
        ])

        content = response.content

        if isinstance(content, list):
            content = "".join(
                [
                    item.get("text", "")
                    if isinstance(item, dict)
                    else str(item)
                    for item in content
                ]
            )

        content = strip_markdown_code_fence(content)
        result = json.loads(content)

        phase2_findings = [
            normalize_finding(finding)
            for finding in result.get("findings", [])
            if isinstance(finding, dict)
        ]

        all_findings = phase1_findings + phase2_findings
        outcome = build_outcome(all_findings)

        return {
            "outcome": outcome,
            "summary": result.get("summary") or "DataSkills validation completed.",
            "risk_level": result.get("risk_level") or "MEDIUM",
            "findings": all_findings,
            "inferences": result.get("inferences") or "None",
        }

    except Exception as e:
        outcome = build_outcome(phase1_findings)

        return {
            "outcome": outcome,
            "summary": (
                "Phase 1 validation completed, but LLM-based DataSkills validation could not be completed."
            ),
            "risk_level": "UNKNOWN",
            "findings": phase1_findings,
            "inferences": (
                f"LLM validation was skipped due to system/configuration error: {str(e)}"
            ),
        }
