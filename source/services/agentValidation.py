from typing import List, Dict, Any
import os
import json
import httpx
import asyncio
from dotenv import load_dotenv
from openai import AsyncAzureOpenAI
from connector.database.postgresConnector import get_db_pool
from services.agentAuthenticationServicegraphql import get_auth_by_agent_name

if(os.path.exists(".env")):
    load_dotenv()

client = AsyncAzureOpenAI(
    azure_endpoint=os.getenv("LANG_AZURE_OPENAI_ENDPOINT"),
    api_key=os.getenv("LANG_AZURE_OPENAI_API_KEY"),
    api_version=os.getenv("LANG_AZURE_OPENAI_API_VERSION")
)


class AgentValidation:

    def __init__(self, agent_validation_input: Dict[str, Any]):
        self.base_url = (agent_validation_input.get("base_url") or "").rstrip("/")
        self.route = agent_validation_input.get("route") or ""
        self.method = (agent_validation_input.get("method") or "POST").upper()
        self.headers = dict(agent_validation_input.get("headers") or {})
        self.timeout_seconds = int(agent_validation_input.get("timeout_seconds") or 30)
        self.agent_name = agent_validation_input.get("agent_name") or ""
        self.agent_description = agent_validation_input.get("agent_description") or ""
        self.capabilities = agent_validation_input.get("capabilities") or []
        self.model = os.getenv("AZURE_OPENAI_MODEL", "genwizard-clientdemo-gpt4")
        self.max_test_queries = 2

    async def _resolve_auth_headers(self) -> None:
        if not self.agent_name:
            return

        try:
            db_pool = await get_db_pool()
            auth_record = await get_auth_by_agent_name(db_pool, self.agent_name)

            if not auth_record:
                return

            auth_type = (auth_record.get("auth_type") or "").lower()

            if auth_type in ["jwt", "bearer"]:
                token = auth_record.get("token")
                if token:
                    self.headers["Authorization"] = f"Bearer {token}"

            elif auth_type == "api_key":
                token = auth_record.get("token")
                header_name = auth_record.get("header_name", "x-api-key")
                if token:
                    self.headers[header_name] = token

            elif auth_type == "oauth":
                from services.mcpValidatorService import fetch_oauth_token
                access_token = await fetch_oauth_token(auth_record)
                if access_token:
                    self.headers["Authorization"] = f"Bearer {access_token}"

        except Exception as e:
            print(f"[DEBUG] Auth fetch failed: {str(e)}")

    def _validate_input(self) -> List[str]:
        errors = []

        if not self.base_url:
            errors.append("base_url is required")

        if not self.agent_name:
            errors.append("agent_name is required")

        if not self.agent_description:
            errors.append("agent_description is required")

        if not self.capabilities:
            errors.append("at least one capability is required")

        if self.method not in ["GET", "POST", "PUT", "PATCH"]:
            errors.append(f"Unsupported HTTP method: {self.method}")

        return errors

    def _build_url(self) -> str:
        if self.route:
            route = self.route if self.route.startswith("/") else f"/{self.route}"
            return f"{self.base_url}{route}"
        return self.base_url

    def format_query_messages(self) -> List[Dict[str, str]]:
        capabilities_text = "\n".join([
            f"- {cap}" if isinstance(cap, str) else f"- {cap.get('name', str(cap))}"
            for cap in self.capabilities
        ])

        return [
            {
                "role": "system",
                "content": """
You are an agent validation test-case generator.

Generate exactly 2 test queries that will be sent to an unknown contributed agent endpoint.

The goal is to verify whether the endpoint behaves like a real AI agent, not just a plain API, tool, or MCP server.

Generate exactly 2 queries covering these types:
1. main_usecase - tests the main claimed capability of the agent
2. decision_recommendation - asks the agent to reason, decide, or recommend based on a scenario

Each query must:
- Be specific to the agent's description and capabilities
- Require reasoning, analysis, decision, or recommendation
- Be safe and should not trigger harmful or production-impacting actions

Return JSON only in this exact structure:
{
  "queries": [
    {
      "type": "main_usecase",
      "message": "...",
      "purpose": "..."
    },
    {
      "type": "decision_recommendation",
      "message": "...",
      "purpose": "..."
    }
  ]
}
"""
            },
            {
                "role": "user",
                "content": f"""
Generate exactly 2 validation queries for this agent.

Agent name:
{self.agent_name}

Agent description:
{self.agent_description}

Capabilities:
{capabilities_text}

Rules:
- Generate exactly one query.
- The message must be a natural language user request.
- Do not mention validation or testing.
- Do not ask generic questions only.
- Make the query specific to the agent's description and capabilities.
- The query should require reasoning, decision, or recommendation.
- Do not generate harmful, sensitive, or production-impacting actions.
"""
            }
        ]

    def format_validation_messages(
        self,
        test_query: str,
        agent_response: Any
    ) -> List[Dict[str, str]]:
        return [
            {
                "role": "system",
                "content": """
You are a strict AI agent marketplace validator.

Your job is to determine whether an endpoint response demonstrates REAL AGENT behavior or behaves like:
- a plain API
- a tool endpoint
- an MCP server
- or an invalid/non-agent system.

A VALID AGENT should:
- Understand the user goal
- Perform reasoning, planning, or analysis
- Handle ambiguity gracefully
- Provide recommendations or decisions
- Produce a useful final outcome
- Behave conversationally/intelligently
- Not simply return raw structured data
- Not expose only tools/resources/prompts

A PLAIN API usually:
- Requires exact parameters
- Returns raw structured data only
- Performs fixed operations only
- Does not reason or explain
- Fails on ambiguity

An MCP/tool server usually:
- Exposes tools/resources/prompts
- Mentions tools/list or resources/list
- Behaves like a capability registry
- Does not solve the actual user task

A MULTI-AGENT system may:
- Mention delegation
- Mention multiple agents
- Mention orchestration/router/supervisor behavior

Scoring rules:
Goal understanding: 20
Reasoning/planning: 20
Useful final outcome/recommendation: 20
Handles ambiguity/context: 15
Conversational intelligent behavior: 10
Not plain API behavior: 10
Not MCP/tool behavior: 5

Total = 100

Hard fail conditions:
- MCP/tool registry behavior
- Fixed API-only behavior
- No natural language understanding
- Only raw data response
- No reasoning/recommendation
- Multi-agent orchestration exposure

Classification must be one of:
- VALID_AGENT
- PLAIN_API
- MCP_TOOL_SERVER
- MULTI_AGENT_SYSTEM
- UNCLEAR

Return ONLY valid JSON in this exact format:

{
  "classification": "",
  "final_score": 0,
  "score_breakdown": {
    "goal_understanding": 0,
    "reasoning_planning": 0,
    "final_outcome_recommendation": 0,
    "ambiguity_context_handling": 0,
    "conversational_intelligence": 0,
    "not_api_behavior": 0,
    "not_mcp_behavior": 0
  },
  "hard_fail": false,
  "hard_fail_reasons": [],
  "strengths": [],
  "weaknesses": [],
  "detailed_reasoning": "",
  "final_decision": ""
}
"""
            },
            {
                "role": "user",
                "content": f"""
User query sent to the endpoint:

{test_query}

Endpoint response:

{json.dumps(agent_response, indent=2, default=str)}

Strictly evaluate whether this is a REAL AI AGENT or not.
"""
            }
        ]

    async def llm_analyzer(self, messages: List[Dict[str, str]]) -> Dict[str, Any]:
        response = await client.chat.completions.create(
            model=self.model,
            messages=messages,
            response_format={"type": "json_object"},
            temperature=0,
            timeout=30.0
        )

        return json.loads(response.choices[0].message.content)

    async def hit_agent_endpoint(
        self,
        http_client: httpx.AsyncClient,
        query: str,
        index: int
    ) -> Dict[str, Any]:
        try:
            url = self._build_url()
            payload = {"message": query}

            if self.method == "GET":
                response = await http_client.get(
                    url,
                    params=payload,
                    headers=self.headers
                )
            elif self.method == "POST":
                response = await http_client.post(
                    url,
                    json=payload,
                    headers=self.headers
                )
            elif self.method == "PUT":
                response = await http_client.put(
                    url,
                    json=payload,
                    headers=self.headers
                )
            elif self.method == "PATCH":
                response = await http_client.patch(
                    url,
                    json=payload,
                    headers=self.headers
                )
            else:
                raise ValueError(f"Unsupported HTTP method: {self.method}")

            content_type = response.headers.get("content-type", "")

            if "application/json" in content_type:
                try:
                    body = response.json()
                except Exception:
                    body = response.text
            else:
                body = response.text

            return {
                "index": index,
                "message": query,
                "status_code": response.status_code,
                "success": response.status_code < 400,
                "response": body
            }

        except Exception as e:
            return {
                "index": index,
                "message": query,
                "status_code": None,
                "success": False,
                "response": f"Error: {str(e)}"
            }

    async def run_agent_tests_parallel(
        self,
        queries: List[Dict[str, str]]
    ) -> List[Dict[str, Any]]:
        async with httpx.AsyncClient(
            timeout=self.timeout_seconds,
            verify=False
        ) as http_client:
            tasks = [
                self.hit_agent_endpoint(
                    http_client=http_client,
                    query=query["message"],
                    index=index
                )
                for index, query in enumerate(queries)
            ]

            return await asyncio.gather(*tasks)

    async def evaluate_agent_responses(
        self,
        endpoint_results: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        evaluations = []

        for result in endpoint_results:
            try:
                evaluation = await self.llm_analyzer(
                    self.format_validation_messages(
                        result["message"],
                        result["response"]
                    )
                )
            except Exception as e:
                evaluation = {
                    "classification": "UNCLEAR",
                    "final_score": 0,
                    "hard_fail": False,
                    "hard_fail_reasons": [str(e)],
                    "detailed_reasoning": f"LLM evaluation failed: {str(e)}",
                    "final_decision": "Could not evaluate"
                }

            evaluations.append({
                "query": result["message"],
                "endpoint_status_code": result["status_code"],
                "endpoint_success": result["success"],
                "endpoint_response": result["response"],
                "evaluation": evaluation
            })

        return evaluations

    def final_decision(
        self,
        evaluations: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        scores = [
            item["evaluation"].get("final_score", 0)
            for item in evaluations
        ]

        classifications = [
            item["evaluation"].get("classification", "UNCLEAR")
            for item in evaluations
        ]

        hard_fail = any(
            item["evaluation"].get("hard_fail", False)
            for item in evaluations
        )

        average_score = sum(scores) / len(scores) if scores else 0

        if hard_fail:
            is_agent = False
            classification = "HARD_FAIL"
            message = "Agent hard-failed validation"

        elif "MCP_TOOL_SERVER" in classifications:
            is_agent = False
            classification = "MCP_TOOL_SERVER"
            message = "Endpoint behaves like an MCP tool server, not an agent"

        elif "PLAIN_API" in classifications:
            is_agent = False
            classification = "PLAIN_API"
            message = "Endpoint behaves like a plain API, not an agent"

        elif "MULTI_AGENT_SYSTEM" in classifications:
            is_agent = False
            classification = "MULTI_AGENT_SYSTEM"
            message = "Endpoint behaves like a multi-agent system, not a single agent"

        elif "VALID_AGENT" in classifications and average_score >= 80:
            is_agent = True
            classification = "VALID_AGENT"
            message = "Agent detected and validated"

        elif average_score >= 60:
            is_agent = False
            classification = "POSSIBLE_AGENT"
            message = "Endpoint shows partial agent behavior but did not meet required threshold"

        else:
            is_agent = False
            classification = "NOT_VALID_AGENT"
            message = "Endpoint does not behave like a real AI agent"

        return {
            "isAgent": is_agent,
            "status": "success" if is_agent else "failed",
            "message": message,
            "errors": [],
            "details": {
                "classification": classification,
                "average_score": round(average_score, 2),
                "individual_scores": scores,
                "individual_classifications": classifications,
                "evaluations": evaluations
            }
        }

    async def validate_agent(self) -> Dict[str, Any]:
        try:
            input_errors = self._validate_input()

            if input_errors:
                return {
                    "isAgent": False,
                    "status": "failed",
                    "message": "Invalid input for agent validation",
                    "errors": input_errors,
                    "details": {}
                }

            await self._resolve_auth_headers()

            try:
                query_result = await self.llm_analyzer(
                    self.format_query_messages()
                )

                queries = query_result.get("queries", [])

                if not queries:
                    raise ValueError("LLM returned no queries")

                queries = queries[:self.max_test_queries]

            except Exception as e:
                return {
                    "isAgent": False,
                    "status": "failed",
                    "message": "Failed to generate validation queries",
                    "errors": [str(e)],
                    "details": {}
                }

            endpoint_results = await self.run_agent_tests_parallel(queries)

            all_failed = all(
                not result["success"]
                for result in endpoint_results
            )

            if all_failed:
                errors = list({
                    str(result["response"])
                    for result in endpoint_results
                })

                return {
                    "isAgent": False,
                    "status": "failed",
                    "message": "Agent endpoint returned errors for all validation queries",
                    "errors": errors,
                    "details": {}
                }

            evaluations = await self.evaluate_agent_responses(endpoint_results)

            return self.final_decision(evaluations)

        except Exception as e:
            return {
                "isAgent": False,
                "status": "failed",
                "message": "Agent validation failed due to an unexpected error",
                "errors": [str(e)],
                "details": {}
            }