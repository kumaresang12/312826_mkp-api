import httpx
import json
import ast
from typing import Any
from uuid import uuid4
from a2a.client import A2ACardResolver
from a2a.client.client import ClientConfig
from a2a.client.client_factory import ClientFactory
#from a2a.types import Message, Part, DataPart

async def internal_a2a_agent_client(payload, headers, base_url, agent_card_route):

    async with httpx.AsyncClient(headers=headers,timeout=httpx.Timeout(connect=10.0, read=None, write=30.0, pool=10.0),follow_redirects=True) as httpx_client:
        try:
            print("Fetching agent card from A2A endpoint...")
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=base_url,
                agent_card_path = agent_card_route,
            )
            # Fetches from default public path
            agent_card = await resolver.get_agent_card()
            print('Successfully fetched public agent card')

        except Exception as e:
            raise RuntimeError('Failed to fetch the public agent card. Cannot continue.') from e
        
        message = Message(
            role='user',
            parts=[Part(root=DataPart(data=payload))],  
            message_id=str(uuid4()),
        )
        
        print("\nmessage for A2A client: ", message)
        client_factory = ClientFactory(config=ClientConfig(streaming=False, httpx_client=httpx_client))
        streaming_client = client_factory.create(agent_card)
        print('A2AClient initialized....')
        streaming_response = streaming_client.send_message(request=message)
        try:
            agentresponse = [chunk async for chunk in streaming_response]
        except Exception as e:
            return {"response": f"Error while receiving response from agent: {str(e)}", "input_required": None}
        finally:
            await streaming_client.close()

        first_response = agentresponse[0]
        if isinstance(first_response, (list, tuple)):
            first_response = first_response[0]

        artifacts = getattr(first_response, "artifacts", None)
        if not artifacts or not getattr(artifacts[0], "parts", None):
            return {
                "response": f"Unexpected agent response shape: {agentresponse}",
                "input_required": None,
            }

        streaming_response_results = artifacts[0].parts
        result = ""
        for text in streaming_response_results:
            text = getattr(text.root, "text", str(text))
            result += text
        return {"response": result, "input_required": None}

def parse_structured_text(text: str) -> Any | None:
    """Best-effort parser for model-generated JSON/Python literals.

    This parser is defensive against extra trailing text so malformed model
    output does not fail the request path with an exception.
    """
    cleaned_text = text.replace("```json", "").replace("```", "").strip()
    if not cleaned_text or not cleaned_text.startswith(("{", "[")):
        return None

    try:
        return json.loads(cleaned_text)
    except json.JSONDecodeError:
        pass

    try:
        parsed_value, _ = json.JSONDecoder().raw_decode(cleaned_text)
        return parsed_value
    except json.JSONDecodeError:
        pass

    try:
        return ast.literal_eval(cleaned_text)
    except (ValueError, SyntaxError):
        return None

def resolve_translation_entry(parsed_data: Any, language_label: str) -> Any:
    if not isinstance(parsed_data, dict):
        raise ValueError(f"Translated manifest must be a dict, got {type(parsed_data).__name__}")

    if language_label in parsed_data:
        return parsed_data[language_label]

    language_code, _, language_name = language_label.partition("-")
    normalized_targets = {
        language_label.casefold(),
        language_code.casefold(),
        language_name.casefold(),
    }

    for key, value in parsed_data.items():
        if not isinstance(key, str):
            continue

        key_code, _, key_name = key.partition("-")
        normalized_key_parts = {
            key.casefold(),
            key_code.casefold(),
            key_name.casefold(),
        }
        if normalized_targets & normalized_key_parts:
            return value

    available_keys = ", ".join(str(key) for key in parsed_data.keys())
    raise KeyError(
        f"No translated manifest found for '{language_label}'. Available keys: {available_keys}"
    )