import json
import copy
import re

from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage

from connector.database.postgresConnector import (
    get_db_pool,
    DBConnectionError
)

from services.appConfigServicegraphql import (
    get_config_by_type_and_name
)


async def fetch_llm_config():
    print("[LLM_CONFIG] Fetching DB pool...")

    db_pool = await get_db_pool()

    print("[LLM_CONFIG] DB pool type:", type(db_pool))

    if isinstance(db_pool, DBConnectionError) or hasattr(db_pool, "error"):
        print("[LLM_CONFIG] DB pool error:", getattr(db_pool, "error", db_pool))
        raise Exception(str(getattr(db_pool, "error", db_pool)))

    print("[LLM_CONFIG] Fetching app config: type=LLM, name=AZUREOPENAI")

    llm_config = await get_config_by_type_and_name(
        db_pool,
        "LLM",
        "AZUREOPENAI"
    )

    print("[LLM_CONFIG] Raw config type:", type(llm_config))
    print("[LLM_CONFIG] Config found:", bool(llm_config))

    if llm_config:
        print("[LLM_CONFIG] Config keys:", list(llm_config.keys()))
        print("[LLM_CONFIG] config_data:", llm_config.get("config_data"))
        print(
            "[LLM_CONFIG] secret_data keys:",
            list((llm_config.get("secret_data") or {}).keys())
        )
        print(
            "[LLM_CONFIG] token present:",
            bool((llm_config.get("secret_data") or {}).get("token"))
        )

    if not llm_config:
        raise Exception(
            "Azure OpenAI configuration not found in the configuration store."
        )

    return llm_config


def initialize_azure_llm(llm_config):
    print("[LLM_INIT] Initializing AzureChatOpenAI...")

    config_data = llm_config.get("config_data") or {}
    secret_data = llm_config.get("secret_data") or {}

    endpoint = config_data.get("endpoint")
    deployment_name = config_data.get("model")
    api_version = config_data.get("version") or "2024-02-15-preview"
    api_key = secret_data.get("token")

    print("[LLM_INIT] endpoint present:", bool(endpoint))
    print("[LLM_INIT] deployment_name:", deployment_name)
    print("[LLM_INIT] api_version:", api_version)
    print("[LLM_INIT] api_key present:", bool(api_key))

    if not endpoint or not api_key or not deployment_name:
        print("[LLM_INIT] Missing values:", {
            "endpoint": bool(endpoint),
            "api_key": bool(api_key),
            "deployment_name": bool(deployment_name),
        })
        raise Exception("Missing Azure OpenAI credentials")

    llm = AzureChatOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        azure_deployment=deployment_name,
        api_version=api_version,
        temperature=0
    )

    print("[LLM_INIT] AzureChatOpenAI initialized successfully")

    return llm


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


def scrub_for_llm(value):
    """
    Recursively scrub sensitive data from values before sending to LLM.
    """
    if isinstance(value, dict):
        scrubbed = {}

        for key, item in value.items():
            key_lower = str(key).lower()

            if key_lower in SENSITIVE_KEYS:
                scrubbed[key] = "[REDACTED]"
            elif key_lower in URL_KEYS:
                scrubbed[key] = "[REDACTED_URL]"
            else:
                scrubbed[key] = scrub_for_llm(item)

        return scrubbed

    if isinstance(value, list):
        return [scrub_for_llm(item) for item in value]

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


async def analyze_manifest_with_llm(
    manifest,
    agent_mode,
    final_output_to_input=None
):
    """
    Analyze manifest with LLM for security and compliance validation.
    """
    print("DEBUG [analyze_manifest_with_llm]: Starting analyze_manifest_with_llm")
    
    llm_config = await fetch_llm_config()
    
    if not llm_config:
        print("ERROR [analyze_manifest_with_llm]: llm_config is None, cannot proceed")
        return {
            "summary": "LLM configuration unavailable",
            "risk_level": "UNKNOWN",
            "top_issues": ["LLM configuration not found or database error"],
            "recommendations": ["Check database connectivity and LLM configuration"]
        }

    print("DEBUG [analyze_manifest_with_llm]: Initializing Azure LLM")
    try:
        llm = initialize_azure_llm(llm_config)
    except Exception as init_error:
        print(f"ERROR [analyze_manifest_with_llm]: Failed to initialize Azure LLM: {str(init_error)}")
        import traceback
        print(f"ERROR [analyze_manifest_with_llm]: Traceback:\n{traceback.format_exc()}")
        return {
            "summary": "LLM initialization failed",
            "risk_level": "UNKNOWN",
            "top_issues": [str(init_error)],
            "recommendations": ["Check Azure OpenAI credentials in database"]
        }

    print("DEBUG [analyze_manifest_with_llm]: Scrubbing manifest data")
    safe_manifest = scrub_for_llm(copy.deepcopy(manifest))
    safe_final_output_to_input = scrub_for_llm(
        copy.deepcopy(final_output_to_input)
    )
    
    analysis_payload = {
        "agent_name": safe_manifest.get("stepName"),
        "description": safe_manifest.get("description"),
        "agent_mode": agent_mode,
        "input_output": safe_manifest.get("input_output", {}),
        "deployment": safe_manifest.get("deployment", {}),
        "final_output_to_input": safe_final_output_to_input
    }

    prompt = f"""
You are an expert AI Agent Manifest Security and Compliance Validator.

Analyze this sanitized manifest deeply.

The manifest has been sanitized before being sent to you:
- secrets are replaced with [REDACTED]
- URLs are replaced with [REDACTED_URL]
- long token-like values are replaced with [REDACTED_SECRET]

Return STRICT JSON only.

Checks to perform:

1. Sensitive Data Exposure
- hardcoded API keys
- tokens
- passwords
- secrets
- bearer tokens
- credentials in examples
- unsafe auth patterns

2. Input/Output Analysis
- validate whether output schema logically matches input expectations
- validate whether final output can be safely passed as input to another step
- detect incompatible schemas
- detect missing required fields
- detect overly generic schemas

3. Protocol Analysis
- invalid A2A/MCP/REST/UI usage
- protocol inconsistencies
- malformed endpoints
- bad transport assumptions

4. Security Best Practices
- missing auth
- insecure examples
- weak validation
- missing schemas
- unsafe defaults

5. UI Agent Risks
- prompt injection exposure
- unsafe rendering
- untrusted HTML/JS risks
- unsafe markdown rendering

Return format:

{{
  "summary": "2-3 line overall summary",
  "risk_level": "LOW|MEDIUM|HIGH",
  "top_issues": [
    "Short issue 1",
    "Short issue 2",
    "Short issue 3"
  ],
  "recommendations": [
    "Short recommendation 1",
    "Short recommendation 2",
    "Short recommendation 3"
  ]
}}

Rules:
- Keep each issue under 1 sentence
- Keep each recommendation under 1 sentence
- Maximum 3 issues
- Maximum 3 recommendations
- Do not return long paragraphs
- Focus only on the most important findings

Manifest:
{json.dumps(analysis_payload, indent=2)}
"""

    print("DEBUG [analyze_manifest_with_llm]: Sending request to LLM")
    try:
        response = await llm.ainvoke([
            HumanMessage(content=prompt)
        ])
        print("DEBUG [analyze_manifest_with_llm]: LLM response received")
    except Exception as llm_error:
        print(f"ERROR [analyze_manifest_with_llm]: LLM invocation failed: {str(llm_error)}")
        import traceback
        print(f"ERROR [analyze_manifest_with_llm]: Traceback:\n{traceback.format_exc()}")
        return {
            "summary": "LLM invocation failed",
            "risk_level": "UNKNOWN",
            "top_issues": [str(llm_error)],
            "recommendations": ["Check Azure OpenAI endpoint connectivity"]
        }

    content = response.content
    print(f"DEBUG [analyze_manifest_with_llm]: Response content type: {type(content)}")

    try:
        if isinstance(content, list):
            print("DEBUG [analyze_manifest_with_llm]: Content is list, joining")
            content = "".join(
                [
                    c.get("text", "")
                    if isinstance(c, dict)
                    else str(c)
                    for c in content
                ]
            )

        print(f"DEBUG [analyze_manifest_with_llm]: Parsing JSON response")
        result = json.loads(content)
        print("DEBUG [analyze_manifest_with_llm]: JSON parsing successful")
        return result

    except Exception as parse_error:
        print(f"ERROR [analyze_manifest_with_llm]: Failed to parse LLM response: {str(parse_error)}")
        print(f"DEBUG [analyze_manifest_with_llm]: Raw content: {content}")
        
        return {
            "summary": "LLM analysis parsing failed",
            "risk_level": "UNKNOWN",
            "issues": [
                {
                    "category": "LLM",
                    "severity": "MEDIUM",
                    "message": str(content),
                    "recommendation": (
                        "Check raw LLM output format"
                    )
                }
            ]
        }