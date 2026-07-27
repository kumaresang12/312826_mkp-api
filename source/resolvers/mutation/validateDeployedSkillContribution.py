import base64
import json
import binascii
from datetime import datetime, timezone

from graphene import Mutation, NonNull, JSONString, String

from schemas.graphql.validateSkillContributionSchema import ValidateSkillContributionOutputSchema
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.languageTranslationService import get_agents

from resolvers.mutation.validateSkillContribution import _validate_deployed_manifest


class ValidateDeployedSkillContributionMutation(Mutation):
    class Arguments:
        manifest = NonNull(JSONString)
        auth_details = String()
        request_headers = String()
        lang = String()

    Output = ValidateSkillContributionOutputSchema

    @require_roles_with_response(ValidateSkillContributionOutputSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        violations = []

        try:
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            manifest = kwargs.get("manifest")
            auth_details_encoded = kwargs.get("auth_details")
            request_headers_encoded = kwargs.get("request_headers")

            if isinstance(manifest, str):
                manifest = json.loads(manifest)

            if not isinstance(manifest, dict):
                return ValidateSkillContributionOutputSchema(
                    status_code=400,
                    status_message="manifest must be a valid JSON object",
                    result="FAIL",
                    violations=violations,
                    manifest=None,
                )

            decoded_auth_details = None
            if auth_details_encoded is not None:
                if not isinstance(auth_details_encoded, str) or not auth_details_encoded.strip():
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="auth_details must be a non-empty base64 encoded string",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                    )

                try:
                    decoded_auth_details_bytes = base64.b64decode(auth_details_encoded, validate=True)
                    decoded_auth_details = json.loads(decoded_auth_details_bytes.decode("utf-8"))
                except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="auth_details must be valid base64 encoded JSON",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                    )

                if not isinstance(decoded_auth_details, dict):
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="decoded auth_details must be a JSON object",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                    )

            decoded_request_headers = None
            if request_headers_encoded is not None:
                if not isinstance(request_headers_encoded, str) or not request_headers_encoded.strip():
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="request_headers must be a non-empty base64 encoded string",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                        translated_status_message="request_headers must be a non-empty base64 encoded string",
                        translated_result="FAIL",
                    )

                try:
                    decoded_request_headers_bytes = base64.b64decode(request_headers_encoded, validate=True)
                    decoded_request_headers = json.loads(decoded_request_headers_bytes.decode("utf-8"))
                except (binascii.Error, UnicodeDecodeError, json.JSONDecodeError):
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="request_headers must be valid base64 encoded JSON",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                        translated_status_message="request_headers must be valid base64 encoded JSON",
                        translated_result="FAIL",
                    )

                if not isinstance(decoded_request_headers, list):
                    return ValidateSkillContributionOutputSchema(
                        status_code=400,
                        status_message="decoded request_headers must be a JSON array",
                        result="FAIL",
                        violations=violations,
                        manifest=None,
                        translated_status_message="decoded request_headers must be a JSON array",
                        translated_result="FAIL",
                    )

            deployed_violations, _ = _validate_deployed_manifest(
                manifest,
                decoded_auth_details,
                decoded_request_headers,
            )
            violations.extend(deployed_violations)

            result = "PASS" if len(violations) == 0 else "FAIL"
            now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            manifest["validation"] = {
                "result": result,
                "validated_at": now_iso,
                "validated_by": updated_by or "system",
            }
            manifest["last_updated"] = now_iso
            manifest.pop("lastUpdated", None)

            # Translate status message and result separately
            lang = kwargs.get("lang", "en-English")
            status_base_message = "Skill validation completed"
            result_text = result  # "PASS" or "FAIL"

            # Prepare for translation - translate message and result separately
            translation_payload = [
                {"message": status_base_message},
                {"result": result_text}
            ]

            # Add violations to translation payload
            for i, violation in enumerate(violations):
                translation_payload.append({f"violation_section_{i}": violation.section})
                translation_payload.append({f"violation_message_{i}": violation.message})

            # Define fields to translate
            translation_fields = ["message", "result"]
            for i in range(len(violations)):
                translation_fields.append(f"violation_section_{i}")
                translation_fields.append(f"violation_message_{i}")

            translated_data = await get_agents(translation_payload, lang, translation_fields)

            # Get translated message and result
            translated_message = translated_data[0]["message"] if translated_data and len(translated_data) > 0 else status_base_message
            translated_result = translated_data[1]["result"] if translated_data and len(translated_data) > 1 else result_text

            # Create violations with translations
            translated_violations = []
            for i, violation in enumerate(violations):
                translated_section = violation.section
                translated_message_text = violation.message

                # Get translations from the response
                section_idx = 2 + (i * 2)  # Starting after message and result
                message_idx = section_idx + 1

                if translated_data and len(translated_data) > section_idx:
                    translated_section = translated_data[section_idx].get(f"violation_section_{i}", violation.section)
                if translated_data and len(translated_data) > message_idx:
                    translated_message_text = translated_data[message_idx].get(f"violation_message_{i}", violation.message)

                translated_violations.append(
                    SkillValidationViolation(
                        section=violation.section,
                        message=violation.message,
                        translated_section=translated_section,
                        translated_message=translated_message_text,
                    )
                )

            return ValidateSkillContributionOutputSchema(
                status_code=200,
                status_message=status_base_message,
                result=result,
                violations=translated_violations,
                manifest=json.dumps(manifest),
                translated_status_message=translated_message,
                translated_result=translated_result,
            )

        except Exception as e:
            return ValidateSkillContributionOutputSchema(
                status_code=500,
                status_message=f"Skill validation failed: {str(e)}",
                result="FAIL",
                violations=violations,
                manifest=None,
                translated_status_message=f"Skill validation failed: {str(e)}",
                translated_result="FAIL",
            )
 