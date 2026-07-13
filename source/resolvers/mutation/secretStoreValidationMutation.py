import json
import os
import base64
import uuid
import graphene
from fastmcp import Client
from schemas.graphql.secretStoreSchema import SecretStoreValidationInput, ValidationResults
from services.auth.check_kcrole_settings import check_roles_secret_validation
from services.auth.contibution_roles import ADMIN


def normalize_error(message: str):

    if not message:
        return "Unknown error"

    msg = message.lower()

    if "invalidclienttokenid" in msg:
        return "Invalid AWS Access Key"

    if "signaturedoesnotmatch" in msg:
        return "Invalid AWS Secret Key"

    if "accessdenied" in msg:
        return "Required IAM permission is missing"

    if "kms" in msg:
        return "KMS permission or key configuration issue"

    return message


class SecretStoreValidation(graphene.Mutation):

    class Arguments:
        input = SecretStoreValidationInput(required=True)

    validation_report = graphene.List(ValidationResults)

    @check_roles_secret_validation(ValidationResults, ADMIN)
    async def mutate(self, info, input):

        report = []
        step_name = input.step_name
        secret_name = input.secret_name

        creds = {
            "access_key": input.access_key,
            "secret_key": input.secret_key,
            "region": input.region,
            "kms_key_id": input.kms_key_id,
        }

        encoded_creds = base64.b64encode(
            json.dumps(creds).encode()
        ).decode()

        try:
            async with Client(os.getenv("SECRET_STORE_MCP_URL")) as client:

                # STEP 1: CREATE SECRET
                if step_name == "create_secret":

                    secret_name = f"validation-{uuid.uuid4()}"

                    response = await client.call_tool(
                        "create_secret",
                        {
                            "credentials": encoded_creds,
                            "name": secret_name,
                            "key_pairs": {"test_key": "test_value"},
                        },
                    )

                else:

                    if not secret_name:
                        return SecretStoreValidation(
                            validation_report=[
                                ValidationResults(
                                    step_name=step_name,
                                    status_code=400,
                                    status="failed",
                                    message="Validation secret not found. Run create step first.",
                                    secret_name=None,
                                )
                            ]
                        )

                    if not secret_name.startswith("validation-"):
                        return SecretStoreValidation(
                            validation_report=[
                                ValidationResults(
                                    step_name=step_name,
                                    status_code=400,
                                    status="failed",
                                    message="Invalid validation secret.",
                                    secret_name=None,
                                )
                            ]
                        )

                    # STEP 2: GET SECRET
                    if step_name == "get_secret":

                        response = await client.call_tool(
                            "fetch_secrets",
                            {
                                "credentials": encoded_creds,
                                "name": secret_name,
                            },
                        )

                    # STEP 3: UPDATE SECRET
                    elif step_name == "update_secret":

                        response = await client.call_tool(
                            "update_secret",
                            {
                                "credentials": encoded_creds,
                                "name": secret_name,
                                "updates": {"updated_key": "updated_value"},
                                "replace_all": False,
                            },
                        )

                    # STEP 4: DELETE SECRET
                    elif step_name == "delete_secret":

                        response = await client.call_tool(
                            "delete_secret",
                            {
                                "credentials": encoded_creds,
                                "name": secret_name,
                            },
                        )

                    else:
                        return SecretStoreValidation(
                            validation_report=[
                                ValidationResults(
                                    step_name=step_name,
                                    status_code=400,
                                    status="failed",
                                    message="Invalid step name.",
                                    secret_name=None,
                                )
                            ]
                        )

                if not response or not hasattr(response, "structured_content"):
                    return SecretStoreValidation(
                        validation_report=[
                            ValidationResults(
                                step_name=step_name,
                                status_code=500,
                                status="failed",
                                message="No response from MCP tool.",
                                secret_name=None,
                            )
                        ]
                    )

                structured = response.structured_content or {}

                status_code = structured.get("status_code", 500)
                raw_message = structured.get("message", "Unknown error")

                status = "passed" if str(status_code).startswith("2") else "failed"
                message = normalize_error(raw_message)

        except Exception as e:
            return SecretStoreValidation(
                validation_report=[
                    ValidationResults(
                        step_name=step_name,
                        status_code=500,
                        status="failed",
                        message=normalize_error(str(e)),
                        secret_name=None,
                    )
                ]
            )

        report.append(
            ValidationResults(
                step_name=step_name,
                status_code=status_code,
                status=status,
                message=message,
                secret_name=secret_name if step_name == "create_secret" else None,
            )
        )

        return SecretStoreValidation(validation_report=report)
