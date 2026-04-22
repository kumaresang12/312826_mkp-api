import asyncio
from uuid import uuid4
import httpx
from a2a.client import A2ACardResolver, A2AClient
from a2a.types import MessageSendParams, SendStreamingMessageRequest
from a2a.client.auth import AuthInterceptor
from services.contributeService import (
    update_validator_status,
    are_all_validators_finished,
    upload_to_object_store,
    update_data_object_store,
)
from services.manifestDetailsService import compliance_check_status_update
from services.fetchSCMConfigService import fetch_scm_config
from services.websocketManagerService import ws_manager
from connector.database import postgresConnector
import json
import logging
import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

logger = logging.getLogger("check-event")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(message)s"
)

class BearerTokenAuthInterceptor(AuthInterceptor):
    def __init__(self, token: str):
        self.token = token

    async def intercept(self, request):
        request.headers["Authorization"] = f"Bearer {self.token}"
        return request

def normalize_chunk(chunk: dict) -> dict:
    """
    Convert raw streaming payload into cleaner event
    """
    result = chunk.get("result", {})
    kind = result.get("kind")
    # --- TASK CREATED ---
    if kind == "task":
        return {
            "type": "task_started",
            "task_id": result.get("id"),
            "context_id": result.get("contextId"),
            "state": result.get("status", {}).get("state"),
            "message": "Starting...",
        }
    # --- STATUS UPDATE ---
    if kind == "status-update":
        status = result.get("status", {})
        message = status.get("message", {})
        parts = message.get("parts", [])
        text = None
        if parts and parts[0].get("kind") == "text":
            text = parts[0].get("text")
        return {
            "type": "status",
            "task_id": result.get("taskId"),
            "state": "failed" if status.get("state") == "input-required" else status.get("state"),
            "message": text,
            "final": result.get("final", False),
            "timestamp": status.get("timestamp"),
        }
    # --- ARTIFACT UPDATE ---
    if kind == "artifact-update":
        artifact = result.get("artifact", {})
        parts = artifact.get("parts", [])
        content = None
        if parts and parts[0].get("kind") == "data":
            content = parts[0].get("data", {})
        return {
            "type": "artifact",
            "task_id": result.get("taskId"),
            "artifact_id": artifact.get("artifactId"),
            "name": artifact.get("name"),
            "content": content,
            "message": "Uploading report to Datahub",
        }
    # --- FALLBACK ---
    return {
        "type": "unknown",
        "raw": chunk,
    }

async def stream( validator_name: str, validation_id: int, *, validator_base_url: str, repo_url: str, scm_type: str, token: str, branch: str, domains: str, contribution_id: str, contribution_asset: str, access_token: str ):
    try:
        async with httpx.AsyncClient(timeout=None) as httpx_client: 
            resolver = A2ACardResolver(
                httpx_client=httpx_client,
                base_url=validator_base_url,
            )
            agent_card = await resolver.get_agent_card()

            if not agent_card.security:
                    client = A2AClient(httpx_client=httpx_client, agent_card=agent_card)
                
            else:            
                for requirement in agent_card.security:
                    for scheme_name in requirement:
                        scheme = agent_card.security_schemes.get(scheme_name)
                        if not scheme:
                            continue
                try:
                    auth_token = access_token
                except Exception as e:
                    raise RuntimeError("Validator authentication failed") from e
                auth_interceptor = BearerTokenAuthInterceptor(auth_token)
                
                # async with httpx.AsyncClient( timeout=60.0, event_hooks={ "request": [auth_interceptor.intercept] } ) as agent_http_client:
                httpx_client.event_hooks = { "request": [auth_interceptor.intercept] }
                client = A2AClient( agent_card=agent_card, httpx_client=httpx_client, )

            send_message_payload = {
                "message": {
                    "role": "user",
                    "parts": [
                        {
                            "kind": "data",
                            "data": {
                                "repo_url": repo_url,
                                "token": token.strip(),
                                "branch": branch,
                                "domains": domains,
                                "contribution_agent": contribution_asset,
                                "scm_type": scm_type,
                                "metadata": {
                                    "contribution_id": contribution_id,
                                    "validation_id": validation_id,
                                },
                            },
                        }
                    ],
                    "message_id": uuid4().hex,
                }
            }

            streaming_request = SendStreamingMessageRequest(
                id=str(uuid4()),
                params=MessageSendParams(**send_message_payload),
            )
            async for chunk in client.send_message_streaming(streaming_request):
                normalized = normalize_chunk(
                    chunk.model_dump(mode="json", exclude_none=True)
                )
                yield json.dumps({
                    "validator_name": validator_name,
                    "validation_id": validation_id,
                    "data": normalized
                })
                if normalized.get("final"):
                    break
    except Exception as e:
        yield json.dumps({
            "type": "error",
            "validator_name": validator_name,
            "message": str(e)
        }) + "\n"

async def upload_artifact(event):
    content = event["data"]["content"]
    tool_response =  await upload_to_object_store(
        content=content["result"], 
        file_name="report.json", 
        file_path=(
            f"contribution/agent/{content['metadata']['contribution_id']}"
            f"/validations/{content['metadata']['validation_id']}"
            f"/report.json"
        ))

    payload = json.loads(tool_response[0]["text"])
    upload_status_code = payload.get("status_code")
    if int(upload_status_code) >= 400:
        raise Exception("Artifact upload failed")

    return tool_response


async def run_validation_checks( *, compliance_checks, validation_ids, payload, access_token ):
    tasks = []
    for check, validation_id in zip(compliance_checks, validation_ids):
        tasks.append(
            asyncio.create_task(
                run_single_check(
                    validator_name=check["validation_name"],
                    validation_id=validation_id,
                    validator_base_url=check["url"],
                    payload=payload,
                    db_pool=await postgresConnector.get_db_pool(),
                    access_token=access_token
                )
            )
        )
    await asyncio.gather(*tasks, return_exceptions=True)


async def run_single_check( *, validator_name: str, validation_id: int, validator_base_url: str, payload, db_pool, access_token ):
    try:
        scm_details = await fetch_scm_config()
        scm = scm_details[0]
        scm_type = {
            "GitHub Enterprise": "github",
            "GitLab": "gitlab",
        }.get(scm.scm_name)

        async for raw_event in stream(
            validator_name=validator_name,
            validation_id=validation_id,
            validator_base_url=validator_base_url,
            repo_url=payload["repo_url"],
            scm_type=scm_type,
            token=scm.token_name,
            branch=payload["branch"],
            domains=payload["domains"],
            contribution_id=payload["contribution_id"],
            contribution_asset=payload["contribution_asset"],
            access_token=access_token
        ):
            event = json.loads(raw_event)
            logger.info(event)
            user = payload["created_by"]

            if event.get("type") == "error":
                await update_validator_status(
                    db_pool=db_pool,
                    validation_id=validation_id,
                    contribution_id=payload["contribution_id"],
                    status="failed"
                )

                await ws_manager.emit(
                    user=user,
                    payload={
                        "type": "validation_event",
                        "contribution_id": str(payload["contribution_id"]),
                        "validator_name": validator_name,
                        "validation_id": validation_id,
                        "message": event.get("message"),
                    }
                )
                return
            
            data = event.get("data", {})
            is_final = data.get("final") is True
            type = data.get("type")
            status = data.get("state")
            mapped_validator_status = None

            if type == "task_started" and status == "submitted":
                await update_validator_status(
                    db_pool=db_pool,
                    validation_id=validation_id,
                    contribution_id=payload["contribution_id"],
                    status="in_progress"
                )
            
            # Update check status when final
            elif type == "status" and is_final:
                mapped_validator_status = (
                    "failed" if status == "input-required"
                    else "passed" if status == "completed"
                    else status
                )
                await update_validator_status(
                    db_pool=db_pool,
                    validation_id=validation_id,
                    contribution_id=payload["contribution_id"],
                    status=mapped_validator_status
                )

            # Publish event to websocket
            await ws_manager.emit(
                user=user,
                payload={
                    "type": "validation_event",
                    "contribution_id": str(payload["contribution_id"]),
                    "validator_name": validator_name,
                    "validation_id": validation_id,
                    "event": event
                }
            )

            if type == "artifact":
                await upload_artifact(event)

            # If final → check all validators
            if is_final:
                all_finished, contribution_status, agent_id, description = (
                    await are_all_validators_finished(
                        db_pool=db_pool,
                        contribution_id=payload["contribution_id"]
                    )
                )

                if all_finished:
                    manifest_update_response = await update_data_object_store(
                        file_path=f"contribution/agent/{payload['contribution_id']}/manifest/manifest.json",
                        file_name="manifest.json",
                        updates={
                            "validator_name": validator_name,
                            "status": mapped_validator_status or status,
                        },
                        update_handler=compliance_check_status_update,
                    )
                    
                    manifest_payload = json.loads(manifest_update_response["upload_response"][0]["text"])
                    manifest_status_code = manifest_payload.get("status_code")
                    if manifest_status_code is not None and int(manifest_status_code) >= 400:
                        raise Exception("Manifest update failed")

                    # Clear replay buffer
                    ws_manager.clear_user_buffer(user)

    except Exception as e:
        print("Error: ", str(e))