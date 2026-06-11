import json
from datetime import datetime, timezone

from graphene import Mutation, NonNull, JSONString

from schemas.graphql.validateSkillContributionSchema import ValidateSkillContributionOutputSchema
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

from resolvers.mutation.validateSkillContribution import _validate_deployed_manifest


class ValidateDeployedSkillContributionMutation(Mutation):
    class Arguments:
        manifest = NonNull(JSONString)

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

            deployed_violations, _ = _validate_deployed_manifest(manifest)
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

            return ValidateSkillContributionOutputSchema(
                status_code=200,
                status_message="Deployed skill validation completed",
                result=result,
                violations=violations,
                manifest=json.dumps(manifest),
            )

        except Exception as e:
            return ValidateSkillContributionOutputSchema(
                status_code=500,
                status_message=f"Skill validation failed: {str(e)}",
                result="FAIL",
                violations=violations,
                manifest=None,
            )
 