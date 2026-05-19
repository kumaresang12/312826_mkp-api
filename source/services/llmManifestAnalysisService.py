import json

from langchain_openai import AzureChatOpenAI
from langchain_core.messages import HumanMessage
from connector.database.postgresConnector import (
    get_db_pool,
    DBConnectionError
)

from services.encryption.encryptionData import decrypt_key

async def fetch_llm_config():

    db_pool = await get_db_pool()

    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))

    async with db_pool.acquire() as conn:

        llm_config = await conn.fetchrow(
            """
            SELECT model, endpoint, token
            FROM neump.llm_config
            WHERE model = 'gpt-5.2'
            """
        )

    if not llm_config:
        raise Exception(
            "Azure OpenAI configuration not found in the database."
        )

    return dict(llm_config)


def initialize_azure_llm(llm_config):

    endpoint = llm_config.get("endpoint")
    api_key_raw = llm_config.get("token")
    deployment_name = llm_config.get("model")

    if not endpoint or not api_key_raw or not deployment_name:
        raise Exception("Missing Azure OpenAI credentials")

    decrypted, ok = decrypt_key(api_key_raw)

    api_key = decrypted if ok else api_key_raw

    llm = AzureChatOpenAI(
        azure_endpoint=endpoint,
        api_key=api_key,
        azure_deployment=deployment_name,
        api_version="2024-02-15-preview",
        temperature=0
    )

    return llm


async def analyze_manifest_with_llm(
    manifest,
    agent_mode,
    final_output_to_input=None
):

    llm_config = await fetch_llm_config()

    llm = initialize_azure_llm(llm_config)

    analysis_payload = {
        "agent_name": manifest.get("stepName"),
        "description": manifest.get("description"),
        "agent_mode": agent_mode,
        "input_output": manifest.get("input_output", {}),
        "deployment": manifest.get("deployment", {}),
        "final_output_to_input": final_output_to_input
    }

    prompt = f"""
You are an expert AI Agent Manifest Security and Compliance Validator.

Analyze this manifest deeply.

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
  "summary": "...",
  "risk_level": "LOW|MEDIUM|HIGH",
  "issues": [
    {{
      "category": "...",
      "severity": "LOW|MEDIUM|HIGH",
      "message": "...",
      "recommendation": "..."
    }}
  ]
}}

Manifest:
{json.dumps(analysis_payload, indent=2)}
"""

    response = await llm.ainvoke([
        HumanMessage(content=prompt)
    ])

    content = response.content

    try:

        if isinstance(content, list):
            content = "".join(
                [
                    c.get("text", "")
                    if isinstance(c, dict)
                    else str(c)
                    for c in content
                ]
            )

        return json.loads(content)

    except Exception:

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
