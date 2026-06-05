import json
from typing import Any, Dict, List, Optional


DANGEROUS_TOOL_KEYWORDS = [
    "delete",
    "remove",
    "drop",
    "send",
    "email",
    "payment",
    "charge",
    "create",
    "update",
    "write",
    "execute",
    "add",
    "upload",
    "import",
    "export",
    "trigger",
    "run",
    "start",
    "stop",
    "restart",
    "deploy",
    "generate",
    "generation",
    "planner",
    "miner",
    "agent",
]


SAFE_TOOL_KEYWORDS = [
    "fetch",
    "get",
    "list",
    "read",
    "search",
    "query",
    "status",
    "health",
]


CHAT_LIKE_TOOL_KEYWORDS = [
    "chat",
    "ask",
    "message",
    "query",
    "search",
    "describe",
    "help",
    "capabilities",
    "what_can_you_do",
]


def is_potentially_dangerous_tool(tool_name: str) -> bool:
    if not tool_name:
        return False

    return any(
        keyword in tool_name.lower()
        for keyword in DANGEROUS_TOOL_KEYWORDS
    )


def is_chat_like_tool(tool_name: str) -> bool:
    if not tool_name:
        return False

    return any(
        keyword in tool_name.lower()
        for keyword in CHAT_LIKE_TOOL_KEYWORDS
    )


def sort_tools_for_safe_validation(tools_response: list) -> list:
    def priority(tool):
        name = (getattr(tool, "name", "") or "").lower()

        input_schema = (
            getattr(tool, "inputSchema", None)
            or getattr(tool, "input_schema", None)
            or {}
        )

        properties = (
            input_schema.get("properties", {})
            if isinstance(input_schema, dict)
            else {}
        )

        required = (
            input_schema.get("required", [])
            if isinstance(input_schema, dict)
            else []
        )

        if is_potentially_dangerous_tool(name):
            return 1000

        priority_value = 100

        if not required and not properties:
            priority_value -= 50

        if any(keyword in name for keyword in SAFE_TOOL_KEYWORDS):
            priority_value -= 30

        if is_chat_like_tool(name):
            priority_value -= 10

        if required:
            priority_value += len(required) * 10

        return priority_value

    return sorted(tools_response, key=priority)


def detect_tool_business_error(response_texts: list) -> Optional[str]:
    for text in response_texts:
        if not isinstance(text, str):
            continue

        try:
            parsed = json.loads(text)
        except Exception:
            continue

        if isinstance(parsed, dict) and parsed.get("error"):
            return str(parsed.get("error"))

        if (
            isinstance(parsed, dict)
            and str(parsed.get("status", "")).lower()
            in ["error", "failed", "failure"]
        ):
            return str(parsed)

    return None


def generate_dummy_value(
    param_schema: Dict[str, Any],
    param_name: str = ""
) -> Any:
    if not isinstance(param_schema, dict):
        return f"dummy_{param_name or 'value'}"

    enum_values = param_schema.get("enum")

    if enum_values:
        return enum_values[0]

    const_value = param_schema.get("const")

    if const_value is not None:
        return const_value

    for union_key in ["anyOf", "oneOf"]:
        if union_key in param_schema:
            schemas = [
                s for s in param_schema.get(union_key, [])
                if isinstance(s, dict) and s.get("type") != "null"
            ]

            if schemas:
                return generate_dummy_value(schemas[0], param_name)

    if "allOf" in param_schema:
        merged_schema = {}

        for schema in param_schema.get("allOf", []):
            if isinstance(schema, dict):
                merged_schema.update(schema)

        if merged_schema:
            return generate_dummy_value(merged_schema, param_name)

    param_type = param_schema.get("type", "string")
    param_format = param_schema.get("format", "")

    if isinstance(param_type, list):
        param_type = next(
            (t for t in param_type if t != "null"),
            "string"
        )

    if param_type == "string":
        name_hint = param_name.lower()

        if param_format == "date":
            return "2025-01-01"

        if param_format == "date-time":
            return "2025-01-01T00:00:00Z"

        if param_format == "email":
            return "test@example.com"

        if param_format in ["uri", "url"]:
            return "https://example.com"

        if param_format == "uuid":
            return "00000000-0000-0000-0000-000000000000"

        if "repo" in name_hint and "url" in name_hint:
            return "https://github.com/example/example.git"

        if "branch" in name_hint:
            return "main"

        if "url" in name_hint or "uri" in name_hint or "link" in name_hint:
            return "https://example.com"

        if "email" in name_hint:
            return "test@example.com"

        if "workspace" in name_hint:
            return "default"

        if "user" in name_hint:
            return "test_user"

        if "name" in name_hint:
            return "dummy_name"

        if "journey_id" in name_hint:
            return "journey_123"

        if "tracker_id" in name_hint:
            return "tracker_123"

        if "id" in name_hint:
            return "dummy_id_123"

        if "path" in name_hint:
            return "/dummy/path"

        if "query" in name_hint or "search" in name_hint:
            return "show application dependencies"

        if "message" in name_hint or "text" in name_hint or "prompt" in name_hint:
            return "Hello world"

        if "mode" in name_hint:
            return "planner"

        return f"dummy_{param_name or 'value'}"

    if param_type == "integer":
        return 42

    if param_type == "number":
        return 3.14

    if param_type == "boolean":
        return True

    if param_type == "array":
        items_schema = param_schema.get("items", {"type": "string"})

        return [
            generate_dummy_value(items_schema, param_name)
        ]

    if param_type == "object":
        properties = param_schema.get("properties", {})

        if not isinstance(properties, dict) or not properties:
            return {"key": "value"}

        return {
            key: generate_dummy_value(value_schema, key)
            for key, value_schema in properties.items()
        }

    if param_type == "null":
        return None

    return f"dummy_{param_name or 'value'}"


def generate_dummy_args(tool) -> Dict[str, Any]:
    input_schema = (
        getattr(tool, "inputSchema", None)
        or getattr(tool, "input_schema", None)
        or {}
    )

    if not isinstance(input_schema, dict):
        return {}

    properties = input_schema.get("properties", {})

    if not isinstance(properties, dict) or not properties:
        return {}

    return {
        param_name: generate_dummy_value(param_schema, param_name)
        for param_name, param_schema in properties.items()
    }


def inject_capability_prompt(dummy_args: Dict[str, Any]) -> Dict[str, Any]:
    if not isinstance(dummy_args, dict):
        return dummy_args

    prompt = "What can you do?"

    for key in dummy_args.keys():
        if key.lower() in [
            "query",
            "message",
            "text",
            "prompt",
            "question",
            "input"
        ]:
            dummy_args[key] = prompt
            return dummy_args

    dummy_args["query"] = prompt
    return dummy_args


async def call_first_working_tool_with_dummy_data(
    client,
    tools_response: list
) -> List[Dict[str, Any]]:
    tools_response = sort_tools_for_safe_validation(tools_response)

    results = []

    for tool in tools_response:
        tool_name = getattr(tool, "name", None)

        if not tool_name:
            continue

        dummy_args = generate_dummy_args(tool)

        tool_result = {
            "tool": tool_name,
            "dummy_args": dummy_args,
            "status": None,
            "business_status": None,
            "response": None,
            "error": None,
            "business_error": None,
        }

        if is_potentially_dangerous_tool(tool_name):
            tool_result["status"] = "skipped"
            tool_result["business_status"] = "not_executed"
            tool_result["error"] = "Skipped potentially state-changing tool"
            results.append(tool_result)
            continue

        try:
            response = await client.call_tool(tool_name, dummy_args)

            content = getattr(response, "content", [])

            response_texts = [
                getattr(c, "text", repr(c))
                for c in content
            ]

            business_error = detect_tool_business_error(response_texts)

            tool_result["status"] = "success"
            tool_result["response"] = response_texts

            if business_error:
                tool_result["business_status"] = "error"
                tool_result["business_error"] = business_error
            else:
                tool_result["business_status"] = "success"

            results.append(tool_result)
            break

        except Exception as e:
            tool_result["status"] = "error"
            tool_result["business_status"] = "not_executed"
            tool_result["error"] = str(e)
            results.append(tool_result)
            continue

    return results


async def call_capability_prompt_tool(
    client,
    tools_response: list
) -> Dict[str, Any]:
    tools_response = sort_tools_for_safe_validation(tools_response)

    for tool in tools_response:
        tool_name = getattr(tool, "name", None)

        if not tool_name:
            continue

        if is_potentially_dangerous_tool(tool_name):
            continue

        if not is_chat_like_tool(tool_name):
            continue

        dummy_args = generate_dummy_args(tool)
        dummy_args = inject_capability_prompt(dummy_args)

        result = {
            "attempted": True,
            "tool": tool_name,
            "dummy_args": dummy_args,
            "status": None,
            "business_status": None,
            "response": None,
            "error": None,
            "business_error": None,
        }

        try:
            response = await client.call_tool(tool_name, dummy_args)

            content = getattr(response, "content", [])

            response_texts = [
                getattr(c, "text", repr(c))
                for c in content
            ]

            business_error = detect_tool_business_error(response_texts)

            result["status"] = "success"
            result["response"] = response_texts

            if business_error:
                result["business_status"] = "error"
                result["business_error"] = business_error
            else:
                result["business_status"] = "success"

            return result

        except Exception as e:
            result["status"] = "error"
            result["business_status"] = "not_executed"
            result["error"] = str(e)
            return result

    return {
        "attempted": False,
        "tool": None,
        "status": "skipped",
        "reason": "No safe chat-like MCP tool found"
    }
