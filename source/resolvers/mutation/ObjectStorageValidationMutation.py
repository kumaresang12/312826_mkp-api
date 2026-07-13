import json
import os
import base64
import graphene
from fastmcp import Client
from schemas.graphql.objectStoreSchema import ObjectStorageInput
from services.auth.check_kcrole_settings import check_roles_object_validation
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER

class ValidationResult(graphene.ObjectType):
    step_name = graphene.String()
    status = graphene.String()
    message = graphene.String()


class ObjectStorageValidation(graphene.Mutation):
    class Arguments:
        input = ObjectStorageInput(required=True)

    validation_report = graphene.List(ValidationResult)

    @check_roles_object_validation(ValidationResult, ADMIN)
    async def mutate(self, info, input):
        report = []

        creds = {
            "access_key": input.access_key,
            "secret_key": input.secret_key,
            "bucket_name": input.bucket_name,
            "region": input.region,
        }

        file_data = {
            "file_path": "contribution/validation_test/test_content.json",
            "file_name": "test_content.json",
            "content": {"key": "content test"},
            "content_type": "application/json",
        }

        storage_type = input.storage_type
        step_name = input.step_name

        encoded_creds = base64.b64encode(
            json.dumps(creds).encode()
        ).decode()

        try:
            async with Client(f"{os.getenv('STORAGE_MCP_URL')}") as client:

                # STEP 1: CHECK CONNECTION

                if step_name == "check_connection":
                    response = await client.call_tool(
                        "connect_storage",
                        {
                            "storage_type": storage_type,
                            "credentials": encoded_creds,
                        },
                    )

                    status = response.structured_content.get("status_code")
                    message = response.structured_content.get("message")

                # STEP 2: CREATE FILE

                elif step_name == "create_file":
                    response = await client.call_tool(
                        "create_file",
                        {
                            "storage_type": storage_type,
                            "credentials": encoded_creds,
                            "file_path": file_data["file_path"],
                            "file_name": file_data["file_name"],
                            "content": file_data["content"],
                            "content_type": file_data["content_type"],
                        },
                    )

                    status = str(response.structured_content.get("status_code"))
                    message = response.structured_content.get("message")

                # STEP 3: READ FILE

                elif step_name == "read_file":
                    response = await client.call_tool(
                        "read_file",
                        {
                            "storage_type": storage_type,
                            "credentials": encoded_creds,
                            "file_name": file_data["file_name"],
                            "file_path": file_data["file_path"],
                        },
                    )

                    status = str(response.structured_content.get("status_code"))
                    message = response.structured_content.get("message")

                # STEP 4: DELETE FILE

                elif step_name == "delete_file":
                    print("delete_file")
                    response = await client.call_tool(
                        "delete_file",
                        {
                            "storage_type": storage_type,
                            "credentials": encoded_creds,
                            "file_name": file_data["file_name"],
                            "file_path": file_data["file_path"],
                        },
                    )
                    status = str(response.structured_content.get("status_code"))
                    message = response.structured_content.get("message")

                else:
                    return ObjectStorageValidation(
                        validation_report=[
                            ValidationResult(
                                step_name=step_name,
                                status="failed",
                                message="Invalid step name"
                            )
                        ]
                    )

        except Exception as e:
            return ObjectStorageValidation(
                validation_report=[
                    ValidationResult(
                        step_name=step_name,
                        status="failed",
                        message=str(e)
                    )
                ]
            )

        report.append(
            ValidationResult(
                step_name=step_name,
                status=status,
                message=message,
            )
        )

        return ObjectStorageValidation(
            validation_report=report
        )



'''mutation {
  objectStorageConfig(input: {
    storageType: "s3",
    accessKey: "your_access_key",
    secretKey: "your_secret_key",
    bucketName: "your_bucket_name",
    region: "us-east-1",
    stepName: "check_connection"
  }) {
    validationReport {
      stepName
      status
      message
    }
  }
}'''
