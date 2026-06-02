import httpx
import time
from uuid import uuid4
from services.mcpValidatorService import validate_mcp_async,check_endpoint_accessibility
from services.a2aValidatorService import validate_a2a_async
from services.llmManifestAnalysisService import analyze_manifest_with_llm
from connector.database.postgresConnector import get_db_pool

def validate_input_parameters(manifest, request_body):
    try:
        input_params = (
            manifest.get("input_output", {})
            .get("input", {})
            .get("input_parameters", {})
        )

        required_params = input_params.get("required", [])

        missing = []
        for param in required_params:
            name = param.get("name")
            if not name:
                continue

            if name not in request_body or request_body[name] in [None, ""]:
                missing.append(name)

        return missing

    except Exception as e:
        return []

def extract_text(request_body):
    if "text" in request_body:
        return request_body["text"]
    elif "input" in request_body:
        if isinstance(request_body["input"], dict):
            return request_body["input"].get("text", "Hello world")
        elif isinstance(request_body["input"], str):
            return request_body["input"]
    return "Hello world"


def build_message_params(request_body, skill_id=None):
    text_content = extract_text(request_body)

    message = {
        "role": "user",
        "parts": [{"text": text_content}],
        "messageId": uuid4().hex
    }

    params = {"message": message}

    for key, value in request_body.items():
        if key not in ["text", "input"]:
            params[key] = value

    if skill_id:
        params["skill"] = skill_id

    return params


async def call_jsonrpc(client, url, method, params, headers):
    try:
        rpc_body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": method,
            "params": params
        }


        response = await client.post(url, json=rpc_body, headers=headers)

        try:
            response_data = response.json()
        except Exception:
            return {
                "status": "error",
                "http_status": response.status_code,
                "response": response.text,
                "protocol": f"json-rpc-{method}"
            }


        if isinstance(response_data, dict):
            if "result" in response_data:
                return {
                    "status": "success",
                    "http_status": response.status_code,
                    "response": response_data["result"],
                    "protocol": f"json-rpc-{method}"
                }

            if "error" in response_data:
                error = response_data["error"]
                error_code = error.get("code")
                error_msg = error.get("message")
                return {
                    "status": "error",
                    "http_status": response.status_code,
                    "response": error,
                    "message": error_msg,
                    "error_code": error_code,
                    "protocol": f"json-rpc-{method}"
                }

        return {
            "status": "error",
            "http_status": response.status_code,
            "response": response_data,
            "protocol": f"json-rpc-{method}"
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "status": "error",
            "message": str(e),
            "protocol": f"json-rpc-{method}"
        }


async def execute_chat_test(
    manifest,
    base_url,
    db_pool,
    agent_mode="REST",
    skill_id=None,
    capabilities=None
):
    try:
        input_output = manifest.get("input_output", {})
        chat_test = (
            input_output.get("input", {})
            .get("input_prompt", {})
            .get("chat_test")
        )

        if not chat_test:
            return {"status": "skipped"}

        endpoint = chat_test.get("endpoint")
        method = chat_test.get("method", "POST").upper()
        request_body = chat_test.get("request_body", {})

        missing_params = validate_input_parameters(manifest, request_body)

        if missing_params:
            return {
                "status": "error",
                "message": f"Missing required input parameters: {missing_params}",
            }

        if not endpoint:
            return {"status": "error", "message": "chat_test.endpoint is missing"}

        test_url = endpoint if endpoint.startswith("http") else f"{base_url.rstrip('/')}{endpoint}"

        headers = {"Content-Type": "application/json"}
        
        if agent_mode == "MCP":
            headers["Accept"] = "application/json, text/event-stream"
        
        agent_name = manifest.get("stepName")

        from services.agentAuthenticationServicegraphql import get_auth_by_agent_name

        if agent_name and db_pool:
            try:
                auth_record = await get_auth_by_agent_name(db_pool, agent_name)
                if auth_record:
                    auth_type = auth_record.get("auth_type", "").lower()

                    if auth_type in ["jwt", "bearer"]:
                        token = auth_record.get("token")
                        if token:
                            headers["Authorization"] = f"Bearer {token}"

                    elif auth_type == "api_key":
                        token = auth_record.get("token")
                        header_name = auth_record.get("header_name", "x-api-key")
                        if token:
                            headers[header_name] = token

                    elif auth_type == "oauth":
                        from services.mcpValidatorService import fetch_oauth_token
                        access_token = await fetch_oauth_token(auth_record)
                        headers["Authorization"] = f"Bearer {access_token}"
            except Exception as e:
                print(f"[DEBUG] Auth fetch failed: {str(e)}")

        if agent_mode == "A2A":

            supports_streaming = (capabilities or {}).get("streaming", False)

            async with httpx.AsyncClient(timeout=30, verify=False) as client:

                if skill_id:

                    skill_params = {**request_body, "skill": skill_id}

                    result = await call_jsonrpc(
                        client,
                        test_url,
                        skill_id,
                        skill_params,
                        headers
                    )

                    if result["status"] == "success":
                        return result

                    if result["status"] == "error" and result.get("error_code") == -32601:
                        print(f"[DEBUG] PATTERN 1 - Method '{skill_id}' not found (-32601), trying message patterns...")
                    else:
                        return result


                params = build_message_params(request_body, skill_id)

                if supports_streaming:
                    order = ["send_stream", "send_message"]
                else:
                    order = ["send_message", "send_stream"]

                for method_name in order:

                    result = await call_jsonrpc(
                        client,
                        test_url,
                        method_name,
                        params,
                        headers
                    )

                    if result["status"] == "success":
                        return result

                    if result["status"] == "error" and result.get("error_code") == -32601:
                        continue
                    else:
                        return result

                return {
                    "status": "error",
                    "message": "All A2A JSON-RPC patterns failed (skill-as-method, send_message, send_stream)",
                    "protocol": "a2a-all-failed"
                }

        async with httpx.AsyncClient(timeout=30, verify=False) as client:

            if method == "POST":
                response = await client.post(test_url, json=request_body, headers=headers)
            elif method == "GET":
                response = await client.get(test_url, params=request_body, headers=headers)
            elif method == "PUT":
                response = await client.put(test_url, json=request_body, headers=headers)
            else:
                return {"status": "error", "message": f"Unsupported method: {method}"}

            status = "success" if 200 <= response.status_code < 400 else "error"

            try:
                response_data = response.json()
            except Exception:
                response_data = response.text

            return {
                "status": status,
                "http_status": response.status_code,
                "response": response_data,
                "protocol": "rest"
            }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {"status": "error", "message": str(e)}


def validate_output_schema(manifest, response_data):
    try:
        output_schema = (
            manifest.get("input_output", {})
            .get("output", {})
            .get("output_schema", {})
        )

        required_fields = output_schema.get("required", [])

        if isinstance(response_data, dict):
            missing = [f for f in required_fields if f not in response_data]
            if missing:
                return {"valid": False, "message": f"Missing fields: {missing}"}

        return {"valid": True}

    except Exception as e:
        return {"valid": False, "message": str(e)}


def extract_chat(chat_test_result, fallback_status=None, fallback_response=None):
    if chat_test_result.get("status") == "success":
        return (
            chat_test_result.get("http_status"),
            chat_test_result.get("response"),
        )
    return fallback_status, fallback_response

async def validate_ui_response_time(
    url,
    headers=None,
    timeout=10,
    slow_threshold=20
):
    warnings = []

    try:
        start = time.time()

        accessibility_result =  await check_endpoint_accessibility(
            url,
            headers or {},
            timeout=timeout
        )

        duration = time.time() - start
        if duration > slow_threshold:
            warnings.append(
                f"Slow UI response time: {duration:.2f}s"
            )

        return {
            "success": True,
            "http_status": accessibility_result.get("http_status"),
            "response_time_seconds": round(duration, 2),
            "warnings": warnings
        }

    except Exception as e:
        warnings.append(
            f"UI response time validation could not be completed: {str(e)}"
        )

        return {
            "success": False,
            "http_status": None,
            "response_time_seconds": None,
            "warnings": warnings
        }

async def validate_security_headers(url, headers=None):
    warnings = []

    try:
        async with httpx.AsyncClient(
            verify=False,
            timeout=10,
            follow_redirects=True
        ) as client:
            response = await client.get(
                url,
                headers=headers or {}
            )

        security_headers = {
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": ["DENY", "SAMEORIGIN"],
            "Strict-Transport-Security": None,
            "Content-Security-Policy": None,
        }

        for header, expected in security_headers.items():
            actual = response.headers.get(header)

            if not actual:
                warnings.append(f"Missing security header: {header}")

            elif isinstance(expected, list):
                if actual.upper() not in expected:
                    warnings.append(f"Weak {header}: {actual}")

            elif isinstance(expected, str):
                if actual.lower() != expected.lower():
                    warnings.append(f"Weak {header}: {actual}")

        return {
            "success": True,
            "http_status": response.status_code,
            "final_url": str(response.url),
            "checked_headers": list(security_headers.keys()),
            "warnings": warnings
        }

    except Exception as e:
        warnings.append(
            f"Security header validation could not be completed: {str(e)}"
        )

        return {
            "success": False,
            "http_status": None,
            "final_url": None,
            "checked_headers": list(security_headers.keys()),
            "warnings": warnings
        }

async def validate_agent_service(manifest, mcp_config=None, a2a_config=None):

    errors = []
    warnings = []
    suggestions = []
    if manifest.get("contributionType") != "Deployed":
        errors.append("Only Deployed agents are supported")

    agent_name = manifest.get("stepName")
    if not agent_name:
        errors.append("stepName is required")

    deployment = manifest.get("deployment", {})
    base_url = deployment.get("service_endpoint", {}).get("base_url")

    if not base_url:
        errors.append("deployment.service_endpoint.base_url is required")

    route = deployment.get("invocation_endpoint", {}).get("route")
    if route and not route.startswith("/"):
        route = "/" + route

    has_ui = str(deployment.get("hasUI", {}).get("enabled", False)).lower() == "true"
    has_mcp = mcp_config is not None
    has_a2a = a2a_config is not None

    if errors:
        return {
            "valid_manifest": False,
            "errors": errors,
            "warnings": warnings,
            "suggestions": [
                "Fix manifest validation errors and re-submit."
            ],
            "agent_name": agent_name,
            "agent_mode": "UI" if has_ui else None,
            "chat_status": None,
            "chat_response": None,
            "ui_validation": None,
            "llmAnalysis": None,
        }

    if not has_ui:
        if has_mcp and has_a2a:
            raise Exception("Only one of mcpConfig or a2aConfig must be provided")
        if not has_mcp and not has_a2a:
            raise Exception("Either mcpConfig or a2aConfig must be provided")

    if has_ui and (has_mcp or has_a2a):
        raise Exception("UI agents cannot have mcpConfig or a2aConfig")

    full_url = f"{base_url.rstrip('/')}{route}" if route else base_url
    pool = await get_db_pool()
    runtime_context = {
        "base_url": base_url,
        "route": route,
        "full_url": full_url,
        "agent_name": agent_name,
    }
    llm_analysis = await analyze_manifest_with_llm(
        manifest=manifest,
        agent_mode="UI",
        final_output_to_input=manifest.get("input_output", {})
    )

    if has_ui:
        ui_headers = {}
        try:
            accessibility_result = await check_endpoint_accessibility(
                full_url,
                ui_headers,
                timeout=5
            )

        except Exception as e:
            accessibility_result = {
            "success": False,
            "http_status": None,
            "message": str(e)
        }

        perf_result = await validate_ui_response_time(
                full_url,
                ui_headers
            )

        security_result = await validate_security_headers(
                full_url,
                ui_headers
            )
        chat = await execute_chat_test(manifest, base_url, pool, agent_mode="UI")

        if not accessibility_result.get("success"):
            errors.append(
                accessibility_result.get(
                    "message",
                    "UI endpoint accessibility validation failed"
                )
            )

            suggestions.append(
                "Verify UI endpoint URL, route, auth headers, and network accessibility."
            )

        if not perf_result.get("success"):
            warnings.extend(
                perf_result.get("warnings", [])
            )

            suggestions.append(
                "Check UI service availability, latency, ingress routing, and backend startup time."
            )
        else:
            warnings.extend(
                perf_result.get("warnings", [])
            )

        if security_result.get("warnings"):
            warnings.extend(
                security_result.get("warnings", [])
            )

            suggestions.append(
                "Configure missing or weak security headers at ingress, reverse proxy, or app server level."
            )

        if chat.get("status") != "success":
            warnings.append(
                f"UI runtime validation could not be fully completed: "
                f"{chat.get('message', 'UI test failed')}"
            )

            suggestions.append(
                "If runtime payload validation is required, configure chat_test.endpoint to point to a backend API endpoint instead of the browser UI route."
            )

        if chat.get("status") == "success":
            schema = validate_output_schema(
                manifest,
                chat.get("response")
            )

            if not schema.get("valid"):
                warnings.append(
                        schema.get("message")
                )

                suggestions.append(
                    "Update output_schema so required fields match the actual UI/API response."
                )

        endpoint_ok = accessibility_result.get("success") is True
        response_time_ok = perf_result.get("success") is True
        valid_manifest = (True 
                if len(errors) == 0  and endpoint_ok and response_time_ok 
                else False)

        return {
            "valid_manifest": valid_manifest,
            "errors": errors,
            "warnings": warnings,
            "suggestions": suggestions,
            "agent_name": agent_name,
            "agent_mode": "UI",
            "chat_status": chat.get("http_status"),
            "chat_response": chat.get("response"),
            "ui_validation": {
                "endpoint_accessibility": accessibility_result,
                "response_time": perf_result,
                "security_headers": security_result
            },
            "llmAnalysis": llm_analysis,
        }
    
    if has_mcp:

        mcp_result = await validate_mcp_async(mcp_config, runtime_context, pool)

        errors += (mcp_result.get("errors") or [])
        warnings += (mcp_result.get("warnings") or [])

        mcp_details = {
            "endpoint": mcp_result.get("mcp_endpoint"),
            "tool_count": mcp_result.get("tool_count"),
            "tools": mcp_result.get("tools"),
        }

        chat_test = await execute_chat_test(manifest, base_url, pool, agent_mode="MCP")
        if chat_test.get("status") != "skipped":
            mcp_details["chat_test"] = chat_test

        chat_status, chat_response = extract_chat(chat_test)

        return {
            "valid_manifest": True,
            "errors": errors,
            "warnings": warnings,
            "agent_name": agent_name,
            "agent_mode": "MCP",
            "chat_status": chat_status,
            "chat_response": chat_response,
            "runtime_context": runtime_context,
            "mcp_details": mcp_details,
        }

    if has_a2a:
        runtime_context["input_output"] = manifest.get("input_output", {})

        a2a_result = await validate_a2a_async(a2a_config, runtime_context, pool)

        warnings += (a2a_result.get("errors") or [])
        warnings += (a2a_result.get("warnings") or [])

        compliance_issues = list(a2a_result.get("compliance_issues", []))

        a2a_details = {
            "valid_a2a": a2a_result.get("valid_a2a"),
            "rpc_endpoint": a2a_result.get("rpc_endpoint"),
            "is_gateway": a2a_result.get("is_gateway"),
        }

        if a2a_result.get("is_gateway"):
            a2a_details["gateway_info"] = a2a_result.get("gateway_info")
            a2a_details["agent_validations"] = a2a_result.get("agent_validations")
        else:
            a2a_details["agent_card"] = a2a_result.get("agent_card")
            a2a_details["capabilities"] = a2a_result.get("capabilities")
            a2a_details["skill_id"] = a2a_result.get("skill_id")

        agent_card = a2a_result.get("agent_card", {})
        capabilities = a2a_result.get("capabilities", {})
        skills = agent_card.get("skills", [])
        skill_id = skills[0].get("id") if skills else None

        chat_test = await execute_chat_test(
            manifest,
            base_url,
            pool,
            agent_mode="A2A",
            skill_id=skill_id,
            capabilities=capabilities
        )

        if chat_test.get("status") == "error":
            error_code = chat_test.get("error_code")
            protocol = chat_test.get("protocol")

            if error_code == -32601 or protocol == "a2a-all-failed":
                compliance_issues.append("Agent execution is not A2A compliant")

                attempted_methods = (
                    [skill_id, "send_message", "send_stream"]
                    if skill_id else ["send_message", "send_stream"]
                )

                compliance_issues.append(
                    f"Attempted methods not supported: {', '.join(str(m) for m in attempted_methods)}"
                )

                compliance_issues.append(
                    "Agent does not support standard A2A patterns (send_message, send_stream)"
                )

                a2a_details["a2a_execution_compliant"] = False

            else:
                warnings.append(
                    f"Execution test issue: {chat_test.get('message', 'Unknown error')}"
                )
                a2a_details["a2a_execution_compliant"] = None
        else:
            a2a_details["a2a_execution_compliant"] = True

        a2a_details["compliance_issues"] = compliance_issues

        if chat_test.get("status") != "skipped":
            a2a_details["chat_test"] = chat_test

        chat_status, chat_response = extract_chat(
            chat_test,
            a2a_result.get("chat_status"),
            a2a_result.get("chat_response"),
        )

        is_chat_success = chat_status == 200

        if not is_chat_success:
            raise Exception(f"A2A validation failed: Agent endpoint returned HTTP {chat_status}")

        if not a2a_result.get("valid_a2a", False):
            warnings.append("Agent card validation failed (schema issues)")

        return {
            "valid_manifest": True,
            "errors": [],  
            "warnings": warnings,
            "agent_name": agent_name,
            "agent_mode": "A2A",
            "chat_status": str(chat_status) if chat_status else None,
            "chat_response": chat_response,
            "runtime_context": runtime_context,
            "a2a_details": a2a_details,
        }
