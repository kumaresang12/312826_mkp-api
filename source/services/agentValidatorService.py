import httpx
from uuid import uuid4
import json
from a2a.types import (
    Message,
    TextPart,
    SendMessageRequest,
    MessageSendParams
)
from services.a2aValidatorService import (
    create_a2a_client
)
from services.mcpValidatorService import validate_mcp_async
from services.a2aValidatorService import validate_a2a_async
from services.llmManifestAnalysisService import analyze_manifest_with_llm
from connector.database.postgresConnector import get_db_pool

def validate_jsonrpc_response(response_data):

    if not isinstance(response_data, dict):
        return {
            "valid": False,
            "message": "Response is not JSON object"
        }

    if response_data.get("jsonrpc") != "2.0":
        return {
            "valid": False,
            "message": "Missing or invalid jsonrpc version"
        }

    if "id" not in response_data:
        return {
            "valid": False,
            "message": "Missing JSON-RPC id"
        }

    if "result" not in response_data and "error" not in response_data:
        return {
            "valid": False,
            "message": "Missing result/error field"
        }

    return {
        "valid": True
    }

def validate_output_mode(result, output_modes):

    if not output_modes:
        return {"valid": True}

    message = result.get("message", {})
    parts = message.get("parts", [])

    if not parts:
        return {
            "valid": False,
            "message": "No message parts found"
        }

    allowed_modes = set(output_modes)

    for part in parts:

        kind = part.get("kind")

        if kind == "text":
            actual_mode = "text/plain"

        elif kind == "data":
            actual_mode = "application/json"

        else:
            actual_mode = f"unknown/{kind}"

        if actual_mode not in allowed_modes:
            return {
                "valid": False,
                "message": (
                    f"Output mode mismatch. "
                    f"Expected one of {list(allowed_modes)}, "
                    f"got {actual_mode}"
                )
            }

    return {"valid": True}

def validate_a2a_message_structure(result):

    if not isinstance(result, dict):
        return {
            "valid": False,
            "message": "A2A result is not object"
        }

    message = result.get("message")

    if not message:
        return {
            "valid": False,
            "message": "Missing message field"
        }

    parts = message.get("parts")

    if not isinstance(parts, list):
        return {
            "valid": False,
            "message": "message.parts must be array"
        }

    return {
        "valid": True
    }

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

def extract_a2a_text(chunk):

    try:

        # SDK streaming may return tuple
        if isinstance(chunk, tuple):
            chunk = chunk[0]

        # SDK wrapper
        if hasattr(chunk, "result"):
            result = chunk.result
        else:
            result = chunk

        # Task object
        if hasattr(result, "status"):

            status = result.status

            if status and status.message:

                parts = getattr(status.message, "parts", [])

                texts = []

                for p in parts:

                    if hasattr(p, "root") and hasattr(p.root, "text"):

                        texts.append(p.root.text)
                    elif hasattr(p, "text"):

                        texts.append(p.text)

                if texts:
                    return "\n".join(texts)

        return str(chunk)

    except Exception:
        return str(chunk)


async def execute_a2a_sdk_test(
    client,
    test_message,
    skill_id=None,
    capabilities=None
):

    try:

        message = Message(
            role="user",
            parts=[
                TextPart(text=test_message)
            ],
            message_id=uuid4().hex,
        )

        print("\n[DEBUG A2A] test_message =", test_message)
        print("[DEBUG A2A] capabilities =", capabilities)

        if hasattr(message, "model_dump"):

            print(
                "[DEBUG A2A] message payload =",
                json.dumps(
                    message.model_dump(
                        mode="json",
                        exclude_none=True
                    ),
                    indent=2
                )
            )

        request = SendMessageRequest(
            id=str(uuid4()),
            params=MessageSendParams(
                message=message
            )
        )

        if hasattr(request, "model_dump"):

            print(
                "[DEBUG A2A] send request =",
                json.dumps(
                    request.model_dump(
                        mode="json",
                        exclude_none=True
                    ),
                    indent=2
                )
            )

        streaming_config = (
            capabilities or {}
        ).get("streaming", {})

        supports_streaming = (
            streaming_config.get("supported", False)
            if isinstance(streaming_config, dict)
            else bool(streaming_config)
        )

        print(
            "[DEBUG A2A] supports_streaming =",
            supports_streaming
        )

        # --------------------------------------------------
        # STREAMING PATH
        # --------------------------------------------------

        if supports_streaming:

            print(
                "[DEBUG A2A] entering streaming execution path"
            )
            print(
                "[DEBUG A2A] client type =",
                type(client)
            )

            print(
                "[DEBUG A2A] available client methods =",
                [m for m in dir(client) if "send" in m.lower()]
            )



            if hasattr(client, "send_message_streaming"):

                print("[DEBUG A2A] using send_message_streaming()")

                stream_response = client.send_message_streaming(
                                    message
                                    )

            elif hasattr(client, "send_streaming_message"):

                print("[DEBUG A2A] using send_streaming_message()")

                stream_response = client.send_streaming_message(
                                    message
                                )

            else:

                print(
                    "[DEBUG A2A] streaming method not available. "
                    "Falling back to send_message()"
                )

                stream_response = client.send_message(message)

            print(
                    "[DEBUG A2A] stream_response type =",
                    type(stream_response)
                    )
            chunks = []

            async for chunk in stream_response:

                chunk_data = extract_a2a_text(chunk)
                chunks.append(chunk_data)

            print(
                "[DEBUG A2A] final stream chunks =",
                json.dumps(chunks, indent=2, default=str)
            )

            return {
                "status": "success",
                "http_status": 200,
                "response": chunks,
                "protocol": "a2a-sdk-stream"
            }

        # --------------------------------------------------
        # NON-STREAMING PATH
        # --------------------------------------------------

        print(
            "[DEBUG A2A] entering send_message execution path"
        )

        response_stream = client.send_message(
                message
        )

        print(
            "[DEBUG A2A] raw response type =",
            type(response_stream)
        )

        print(
            "[DEBUG A2A] raw response =",
            response_stream
        )

        chunks = []

        async for chunk in response_stream:

            print(
                "[DEBUG A2A] received response chunk =",
                chunk
            )

            if hasattr(chunk, "model_dump"):

                chunk_data = chunk.model_dump(
                    mode="json",
                    exclude_none=True
                )

            else:
                chunk_data = str(chunk)

            chunks.append(chunk_data)

        print(
            "[DEBUG A2A] final collected chunks =",
            json.dumps(chunks, indent=2, default=str)
        )

        normalized = chunks

        return {
            "status": "success",
            "http_status": 200,
            "response": normalized,
            "protocol": "a2a-sdk"
        }

    except Exception as e:

        import traceback

        print("\n[DEBUG A2A] SDK EXECUTION FAILED")
        print("[DEBUG A2A] exception type =", type(e))
        print("[DEBUG A2A] exception =", str(e))

        traceback.print_exc()

        return {
            "status": "error",
            "message": str(e),
            "protocol": "a2a-sdk",
            "http_status": 500
        }

async def execute_chat_test(
    manifest,
    base_url,
    db_pool,
    agent_mode="REST",
    skill_id=None,
    capabilities=None,
    input_modes=None,
    output_modes=None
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

        if endpoint.startswith("http"):
            test_url = endpoint

        elif base_url.rstrip("/").endswith(endpoint):
            test_url = base_url.rstrip("/")

        else:
            test_url = f"{base_url.rstrip('/')}{endpoint}"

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

            try:

                headers_for_sdk = {}

                agent_name = manifest.get("stepName")

                if agent_name and db_pool:

                    from services.a2aValidatorService import build_headers_from_db

                    headers_for_sdk = await build_headers_from_db(
                        agent_name,
                        db_pool
                    )

                client, httpx_client, agent_card = await create_a2a_client(
                    base_url=test_url,
                    headers=headers_for_sdk
                )
                
                skills = []

                try:
                    skills = [
                        {
                            "id": getattr(skill, "id", ""),
                            "examples": list(
                                getattr(skill, "examples", [])
                            )
                        }
                        for skill in getattr(agent_card, "skills", [])
                    ]
                except Exception:
                    pass

                test_message = "what can you do?"

                for skill in skills:

                    examples = skill.get("examples") or []

                    if examples:
                        test_message = examples[0]
                        break

                result = await execute_a2a_sdk_test(
                    client=client,
                    test_message=test_message,
                    skill_id=skill_id,
                    capabilities=capabilities
                )
                print(
                "\n[DEBUG A2A] execute_a2a_sdk_test result =",
                json.dumps(result, indent=2, default=str)
                )
                await client.close()

                if httpx_client:
                    await httpx_client.aclose()

                return result

            except Exception as e:

                import traceback
                traceback.print_exc()

                return {
                    "status": "error",
                    "message": str(e),
                    "protocol": "a2a-sdk"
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


async def validate_agent_service(manifest, mcp_config=None, a2a_config=None):

    errors = []
    warnings = []
    if manifest.get("contributionType") != "Deployed":
        raise Exception("Only Deployed agents are supported")

    agent_name = manifest.get("stepName")
    if not agent_name:
        raise Exception("stepName is required")

    deployment = manifest.get("deployment", {})
    base_url = deployment.get("service_endpoint", {}).get("base_url")

    if not base_url:
        raise Exception("deployment.service_endpoint.base_url is required")

    route = deployment.get("invocation_endpoint", {}).get("route")
    if route and not route.startswith("/"):
        route = "/" + route

    has_ui = str(deployment.get("hasUI", {}).get("enabled", False)).lower() == "true"
    has_mcp = mcp_config is not None
    has_a2a = a2a_config is not None

    if not has_ui:
        if has_mcp and has_a2a:
            raise Exception("Only one of mcpConfig or a2aConfig must be provided")
        if not has_mcp and not has_a2a:
            raise Exception("Either mcpConfig or a2aConfig must be provided")

    if has_ui and (has_mcp or has_a2a):
        raise Exception("UI agents cannot have mcpConfig or a2aConfig")

    full_url = f"{base_url.rstrip('/')}{route}" if route else None
    pool = await get_db_pool()
    runtime_context = {
        "base_url": base_url,
        "route": route,
        "full_url": full_url,
        "agent_name": agent_name,
    }

    
    if has_ui:
        detected_agent_mode = "UI"
    elif has_mcp:
        detected_agent_mode = "MCP"
    elif has_a2a:
        detected_agent_mode = "A2A"
    llm_analysis = await analyze_manifest_with_llm(
        manifest=manifest,
        agent_mode=detected_agent_mode,
        final_output_to_input=manifest.get("input_output", {})
    )
    print("\n[DEBUG LLM] llm_analysis type =", type(llm_analysis))
    print(
    "[DEBUG LLM] llm_analysis =",
    json.dumps(llm_analysis, indent=2, default=str)
    )

    if has_ui:
        chat = await execute_chat_test(manifest, base_url, pool, agent_mode="UI")

        if chat.get("status") != "success":
            raise Exception(chat.get("message", "UI test failed"))

        schema = validate_output_schema(manifest, chat.get("response"))
        if not schema.get("valid"):
            warnings.append(schema.get("message"))

        return {
            "valid_manifest": True,
            "errors": errors,
            "warnings": warnings,
            "agent_name": agent_name,
            "agent_mode": "UI",
            "chat_status": chat.get("http_status"),
            "chat_response": chat.get("response"),
            "runtime_context": runtime_context,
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
            "llmAnalysis": llm_analysis,
        }

    if has_a2a:
        runtime_context["input_output"] = manifest.get("input_output", {})

        a2a_result = await validate_a2a_async(a2a_config, runtime_context, pool)

        errors += (a2a_result.get("errors") or [])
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
        skills = agent_card.get("skills") or []
        if not skills:

            warnings.append(
                "Agent card has no skills defined. "
                "Unable to determine input/output modes or execute skill-based validation."
            )

            skill_id = None

            input_modes = (
                agent_card.get("defaultInputModes")
                or ["text/plain"]
            )

            output_modes = (
                agent_card.get("defaultOutputModes")
                or ["text/plain"]
            )

        else:

            primary_skill = skills[0]

            skill_id = primary_skill.get("id")

            input_modes = (
            primary_skill.get("inputModes")
            or agent_card.get("defaultInputModes")
            or ["text/plain"]
            )

            output_modes = (
                primary_skill.get("outputModes")
                or agent_card.get("defaultOutputModes")
                or ["text/plain"]
            )
        if not skills:

            raise Exception(
                "A2A validation failed: Agent card does not contain any skills"
            )

        chat_test = await execute_chat_test(
            manifest,
            a2a_result.get("rpc_endpoint") or base_url,
            pool,
            agent_mode="A2A",
            skill_id=skill_id,
            capabilities=capabilities,
            input_modes=input_modes,
            output_modes=output_modes
        )

        if chat_test.get("status") == "error":
            error_code = chat_test.get("error_code")
            protocol = chat_test.get("protocol")

            if error_code == -32601 or protocol == "a2a-all-failed":
                compliance_issues.append("Agent execution is not A2A compliant")

                attempted_methods = ["send_message", "send_stream"]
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
        print(
           "\n[DEBUG A2A] final chat_test =",
            json.dumps(chat_test, indent=2, default=str)
        )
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
            "llmAnalysis": llm_analysis,
        }
