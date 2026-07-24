import json
import os
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum

from confluent_kafka import Producer
from langchain_openai import AzureChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from services.getManifestAndConfigService import get_manifest_and_config
from services.validateA2AAgentService import fetch_llm_config, validate_a2a_agent_service
from services.contributeService import upload_to_object_store


class ValidationResult(Enum):
    """Enum for validation result statuses"""
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"


def generate_unique_validation_id() -> str:
    """
    Generate a unique validation ID using UUID and timestamp.
    Format: timestamp-uuid
    """
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    unique_id = str(uuid.uuid4()).replace("-", "")[:12]
    return f"{timestamp}-{unique_id}"


def get_current_utc_timestamp() -> str:
    """Get current UTC timestamp in ISO format"""
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ")


def create_validation_item(
    validation_type: str,
    result: ValidationResult,
    details: Optional[Dict[str, Any]] = None,
    errors: Optional[List[str]] = None,
    warnings: Optional[List[str]] = None,
    suggested_corrections: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Create a structured validation item for the report.
    
    Args:
        validation_type: Type of validation (e.g., "manifest_presence", "agent_card_fetch")
        result: ValidationResult enum value
        details: Dictionary containing validation-specific details
        errors: List of error messages
        warnings: List of warning messages
        suggested_corrections: List of suggested corrections
    
    Returns:
        Dictionary representing a single validation item
    """
    return {
        "validation_type": validation_type,
        "result": result.value,
        "details": details or {},
        "errors": errors or [],
        "warnings": warnings or [],
        "suggested_corrections": suggested_corrections or [],
    }


async def generate_summary_message(
    validations: List[Dict[str, Any]],
    summary: Dict[str, int],
) -> Optional[str]:
    """
    Generate a human-readable summary message using LLM based on validation results.
    Includes failure details and suggested corrections from validation checkpoints.
    
    Args:
        validations: List of validation items
        summary: Dictionary with validation counts (total, passed, failed, warnings)
    
    Returns:
        Summary message string with multiple sentences and remediation suggestions, or None if LLM is unavailable
    """
    try:
        
        # Collect failed validations
        failed_validations = [v for v in validations if v.get("result") == "FAIL"]
        
        if not failed_validations and summary.get("failed", 0) == 0:
            # All passed - generate comprehensive success message
            total = summary.get('total_validations', 0)
            passed = summary.get('passed', 0)
            return f"Validation completed successfully. All {total} validation checks passed for the agent. The agent is fully compliant with A2A protocol requirements and is ready for deployment."
        
        # Extract failure details with suggested corrections
        failures = []
        for v in failed_validations:
            validation_type = v.get("validation_type", "unknown")
            errors = v.get("errors", [])
            error_msg = errors[0] if errors else "Unknown error"
            suggested_corrections = v.get("suggested_corrections", [])
            
            failure_entry = f"- {validation_type}: {error_msg}"
            if suggested_corrections:
                corrections_text = "; ".join(suggested_corrections)
                failure_entry += f" [Suggested fix: {corrections_text}]"
            failures.append(failure_entry)
        
        # Build context for LLM
        failure_details = "\n".join(failures)
        prompt = f"""
Generate a concise professional summary message for an A2A agent validation report in 3-4 sentences.

Validation Summary:
- Total validations: {summary.get('total_validations', 0)}
- Passed: {summary.get('passed', 0)}
- Failed: {summary.get('failed', 0)}
- Warnings: {summary.get('warnings', 0)}

Failed Validations with Suggested Fixes:
{failure_details}

Provide a brief summary that:
1. States the overall result (passed/failed count)
2. Describes each failed validation and its suggested fix
3. Is clear and actionable
Keep the response to exactly 3-4 sentences maximum.

Example: "Validation completed with 8 of 9 checks passed. OAuth token fetch failed due to invalid credentials. Verify your OAuth client ID and secret in environment variables. Re-run validation once credentials are updated."
"""
        
        # Fetch LLM config from app config store
        llm_config = await fetch_llm_config()
        if not llm_config:
            # Fallback to basic message if LLM unavailable
            return f"Validation completed: {summary.get('passed', 0)}/{summary.get('total_validations', 0)} checks passed."
        
        config_data = llm_config.get("config_data") or {}
        secret_data = llm_config.get("secret_data") or {}
        api_key = secret_data.get("token")
        
        llm = AzureChatOpenAI(
            azure_endpoint=config_data.get("endpoint"),
            api_key=api_key,
            azure_deployment=config_data.get("model"),
            api_version=config_data.get("version") or "2024-02-15-preview",
            temperature=0,
        )
        
        system_msg = SystemMessage(content="You are a professional technical summary generator that provides clear, actionable guidance.")
        human_msg = HumanMessage(content=prompt)
        
        response_msg = llm.invoke([system_msg, human_msg])
        summary_message = response_msg.content if hasattr(response_msg, "content") else str(response_msg)
        return summary_message.strip()
    
    except Exception as exc:
        # Log the error but don't fail - return basic fallback message
        print(f"Failed to generate LLM summary message: {str(exc)}")
        return f"Validation completed: {summary.get('passed', 0)}/{summary.get('total_validations', 0)} checks passed."


def calculate_summary(validations: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Calculate summary statistics from validations list.
    
    Args:
        validations: List of validation items
    
    Returns:
        Dictionary with counts of total, passed, failed, warnings (summary_message is added later)
    """
    total = len(validations)
    passed = sum(1 for v in validations if v.get("result") == ValidationResult.PASS.value)
    failed = sum(1 for v in validations if v.get("result") == ValidationResult.FAIL.value)
    warnings = sum(1 for v in validations if v.get("warnings") and len(v.get("warnings", [])) > 0)
    
    return {
        "total_validations": total,
        "passed": passed,
        "failed": failed,
        "warnings": warnings,
    }


def determine_overall_result(summary: Dict[str, int]) -> str:
    """
    Determine overall validation result based on summary.
    Returns PASS if failed count is 0, otherwise FAIL.
    
    Args:
        summary: Summary dictionary with validation counts
    
    Returns:
        "PASS" or "FAIL"
    """
    return ValidationResult.PASS.value if summary.get("failed", 0) == 0 else ValidationResult.FAIL.value


def build_validation_report(
    validation_name: str,
    agent_name: str,
    protocol: str,
    validations: List[Dict[str, Any]],
    validation_id: Optional[str] = None,
    validated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build the complete validation report.
    
    Args:
        validation_name: Name of the validation (e.g., "A2A validation")
        agent_name: Name of the agent being validated
        protocol: Protocol used (e.g., "a2a")
        validations: List of validation items
        validation_id: Optional validation ID (generated if not provided)
        validated_at: Optional timestamp (generated if not provided)
    
    Returns:
        Complete validation report dictionary
    """
    validation_id = validation_id or generate_unique_validation_id()
    validated_at = validated_at or get_current_utc_timestamp()
    summary = calculate_summary(validations)
    overall_result = determine_overall_result(summary)
    
    return {
        "validation_name": validation_name,
        "validation_id": validation_id,
        "validated_at": validated_at,
        "agent_name": agent_name,
        "protocol": protocol,
        "overall_result": overall_result,
        "summary": summary,
        "validations": validations,
    }


def extract_validations_from_service_response(
    service_response: Dict[str, Any],
    validation_context: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Extract validation information from service response and validation context.
    This function maps the service response fields to structured validation items.
    
    Args:
        service_response: Response from validation service
        validation_context: List of validation items collected during validation flow
    
    Returns:
        List of validation items for the report
    """
    return validation_context


async def generate_a2a_validation_report(
    agent_name: str,
    validation_checkpoint_data: List[Dict[str, Any]],
    validation_id: Optional[str] = None,
    validated_at: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Generate A2A validation report with checkpoints.
    
    Args:
        agent_name: Name of the agent being validated
        validation_checkpoint_data: List of validation checkpoint data collected during validation
        validation_id: Optional unique validation ID
        validated_at: Optional timestamp
    
    Returns:
        Complete validation report
    """
    report = build_validation_report(
        validation_name="A2A validation",
        agent_name=agent_name,
        protocol="a2a",
        validations=validation_checkpoint_data,
        validation_id=validation_id,
        validated_at=validated_at,
    )
    
    # Generate LLM-based summary message
    try:
        summary_message = await generate_summary_message(validation_checkpoint_data, report.get("summary", {}))
        if summary_message:
            report["summary"]["summary_message"] = summary_message
    except Exception as exc:
        print(f"Failed to generate summary message: {str(exc)}")
        # Gracefully continue without summary message
    
    # Print report for debugging (kept in-memory; not saved to file)
    try:
        print("A2A validation report:")
        print(json.dumps(report, indent=2))
    except Exception:
        # Fallback to raw print if serialization fails
        try:
            print("A2A validation report (raw):", report)
        except Exception:
            pass

    # Publish report to Kafka after generation and record delivery status.
    pushed_to_kafka = False
    try:
        pushed_to_kafka = publish_report_to_kafka(agent_name, report)
    except Exception:
        pushed_to_kafka = False

    report["reportPushedtoKafka"] = pushed_to_kafka
    return report


def generate_json_report(report: Dict[str, Any]) -> str:
    """
    Convert report dictionary to JSON string.
    
    Args:
        report: Report dictionary
    
    Returns:
        JSON string representation of report
    """
    return json.dumps(report, indent=2)


def build_report_file_name(agent_name: str) -> str:
    """Build report filename in the format <agent-name>-<YYYY-MM-DD>.json."""
    safe_agent_name = str(agent_name or "Unknown").strip() or "Unknown"
    report_date = datetime.utcnow().strftime("%Y-%m-%d")
    return f"{safe_agent_name}-{report_date}.json"


def _get_kafka_producer() -> Producer:
    return Producer({
        "bootstrap.servers": os.getenv("KAFKA_BOOTSTRAP_SERVERS"),
        "security.protocol": os.getenv("KAFKA_SECURITY_PROTOCOL"),
        "sasl.mechanism": os.getenv("KAFKA_SASL_MECHANISM"),
        "sasl.username": os.getenv("KAFKA_SASL_USERNAME"),
        "sasl.password": os.getenv("KAFKA_SASL_PASSWORD"),
        "ssl.ca.location": os.getenv("KAFKA_CA_LOCATION")
    })


def publish_report_to_kafka(agent_name: str, report: Dict[str, Any]) -> bool:
    """Publish the generated validation report to Kafka and return success status."""
    producer = _get_kafka_producer()
    report_date = datetime.utcnow().strftime("%Y-%m-%d")
    report_name = f"{agent_name}-{report_date}"
    kafka_key = f"{agent_name}_{report_date}"

    report_to_send = dict(report)
    report_to_send["report_name"] = report_name

    try:
        producer.produce(
            topic=os.getenv("KAFKA_TOPIC_FOR_REPORT"),
            key=kafka_key,
            value=json.dumps(report_to_send),
        )
        flush_result = producer.flush()
        return flush_result == 0
    except Exception:
        return False


# Helper function to build validation items from common validation scenarios

def validation_item_from_check(
    validation_type: str,
    check_passed: bool,
    details: Optional[Dict[str, Any]] = None,
    error_message: Optional[str] = None,
    warning_messages: Optional[List[str]] = None,
    suggested_fixes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    """
    Helper to create validation items from boolean check results.
    
    Args:
        validation_type: Type of validation check
        check_passed: Whether the check passed
        details: Details about the validation
        error_message: Error message if check failed
        warning_messages: List of warning messages
        suggested_fixes: List of suggested corrections
    
    Returns:
        Validation item dictionary
    """
    result = ValidationResult.PASS if check_passed else ValidationResult.FAIL
    errors = [error_message] if error_message and not check_passed else []
    warnings = warning_messages or []
    corrections = suggested_fixes or []
    
    return create_validation_item(
        validation_type=validation_type,
        result=result,
        details=details,
        errors=errors,
        warnings=warnings,
        suggested_corrections=corrections,
    )


async def generate_a2a_report_from_manifest_and_contribution(
    contribution_id: str,
) -> Dict[str, Any]:
    """Wrapper used by GraphQL query to trigger validation and return report payload."""
    if not contribution_id or not str(contribution_id).strip():
        return {
            "status_code": 400,
            "status_message": "contribution_id is required",
            "validation_response": None,
            "report": None,
        }

    manifest_result = await get_manifest_and_config(contribution_id=str(contribution_id))
    if manifest_result.get("status") != "SUCCESS":
        return {
            "status_code": 400,
            "status_message": manifest_result.get("status_message", "Failed to fetch manifest from object store"),
            "validation_response": None,
            "report": None,
        }

    manifest = manifest_result["data"].get("manifest")
    if not isinstance(manifest, dict):
        return {
            "status_code": 400,
            "status_message": "Manifest file must be a JSON object",
            "validation_response": None,
            "report": None,
        }

    agent_name = manifest.get("stepName") or manifest.get("step_name")
    validation_response = await validate_a2a_agent_service(
        a2a_config=None,
        agent_name=agent_name,
        manifest_file=manifest,
    )

    response_data = validation_response.get("data") or {}
    checkpoints = response_data.get("validation_checkpoints") or response_data.get("validationCheckpoints") or []

    report = await generate_a2a_validation_report(
        agent_name=agent_name or "Unknown",
        validation_checkpoint_data=checkpoints,
        validation_id=str(contribution_id),
        validated_at=get_current_utc_timestamp(),
    )

    report_file_name = build_report_file_name(agent_name or "Unknown")
    report_store_path = (
        f"contribution/agent/{str(contribution_id)}/report/{report_file_name}"
    )

    try:
        await upload_to_object_store(
            content=report,
            file_name=report_file_name,
            file_path=report_store_path,
            content_type="application/json",
        )
    except Exception as exc:
        return {
            "status_code": 500,
            "status_message": "Report generated but failed to upload to object store",
            "validation_response": {
                "validation_response": validation_response,
                "upload_error": str(exc),
            },
            "report": report,
            "report_name": report_file_name,
        }

    return {
        "status_code": validation_response.get("status_code", 500),
        "status_message": validation_response.get("status_message", "Validation failed"),
        "validation_response": validation_response,
        "report": report,
        "report_name": report_file_name,
    }
