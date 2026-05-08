from functools import wraps
from services.auth.contibution_roles import USER


def check_roles_data_string(response_model, *allowed_roles):
    """
    response_model -> GraphQL Output Schema class
    allowed_roles -> roles allowed to access resolver
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            # No user
            if not user:
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data="User not authorizerd to perform the action"
                )

            user_roles = user.get("roles", [])

            # Role not allowed
            role_patterns = allowed_roles or (USER,)
            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data="User not authorized to perform the action"
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_data_none(response_model, *allowed_roles):
    """For object/string data → return data=None on unauthorized"""

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=None
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=None
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_data_list(response_model, *allowed_roles):
    """For list data → return data=[] on unauthorized"""

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=[]
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=[]
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_vector(response_model, *allowed_roles):
    """For addVectorConfig type response"""

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    success=False,
                    vector_config_id=None,
                    username=None,
                    error_code=401,
                    message="User not authorized to perform the action"
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    success=False,
                    vector_config_id=None,
                    username=None,
                    error_code=401,
                    message="User not authorized to perform the action"
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_status(response_model, *allowed_roles):
    """For responses having only statusCode and statusMessage"""

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    status_code=401,
                    status_message="Unauthorized"
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized"
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_vector_updates(response_model, *allowed_roles):
    """For update/delete vector config type response"""

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    success=False,
                    username=None,
                    error_code=401,
                    message="User not authorized to perform the action"
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    success=False,
                    username=None,
                    error_code=401,
                    message="User not authorized to perform the action"
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_save_secret(response_model, *allowed_roles):
    """
    For responses having:
    status_code
    status
    message
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    status_code=401,
                    status="Unauthorized",
                    message="User not authorized to perform the action"
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status_code=401,
                    status="Unauthorized",
                    message="User not authorized to perform the action"
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_object_validation(validation_result_model, *allowed_roles):
    """
    For ObjectStorageValidation response having:
    validation_report = List(ValidationResult)
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return {
                    "validation_report": [
                        validation_result_model(
                            step_name=None,
                            status="Unauthorized",
                            message="User not authorized to perform the action"
                        )
                    ]
                }

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return {
                    "validation_report": [
                        validation_result_model(
                            step_name=None,
                            status="Unauthorized",
                            message="User not authorized to perform the action"
                        )
                    ]
                }

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_secret_validation(validation_result_model, *allowed_roles):
    """
    For SecretStoreValidation response having:
    validation_report = List(ValidationResults)
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return {
                    "validation_report": [
                        validation_result_model(
                            step_name=None,
                            status_code=401,
                            status="Unauthorized",
                            message="User not authorized to perform the action",
                            secret_name=None
                        )
                    ]
                }

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return {
                    "validation_report": [
                        validation_result_model(
                            step_name=None,
                            status_code=401,
                            status="Unauthorized",
                            message="User not authorized to perform the action",
                            secret_name=None
                        )
                    ]
                }

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_fetch_tools(response_model, *allowed_roles):
    """
    For responses having:
    status
    status_code
    details
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return response_model(
                    status="Unauthorized",
                    status_code=401,
                    details=None
                )

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    status="Unauthorized",
                    status_code=401,
                    details=None
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_object_store_config(output_model, *allowed_roles):
    """
    For ObjectStoreConfiguration response having:
    object_storage_config_output = List(ObjectStoreConfigOutputSchema)
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return {
                    "object_storage_config_output": [
                        output_model(
                            status_code=401,
                            status_message="Unauthorized",
                            data="User not authorized to perform the action"
                        )
                    ]
                }

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return {
                    "object_storage_config_output": [
                        output_model(
                            status_code=401,
                            status_message="Unauthorized",
                            data="User not authorized to perform the action"
                        )
                    ]
                }

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def check_roles_scm_config(output_model, *allowed_roles):
    """
    For SCMConfigMutation response having:
    SCMConfigoutput = List(SCMConfigOutputSchema)
    """

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            if not user:
                return {
                    "SCMConfigoutput": [
                        output_model(
                            status_code=401,
                            status_message="Unauthorized",
                            data="User not authorized to perform the action"
                        )
                    ]
                }

            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)

            if not any(role in user_roles for role in role_patterns):
                return {
                    "SCMConfigoutput": [
                        output_model(
                            status_code=401,
                            status_message="Unauthorized",
                            data="User not authorized to perform the action"
                        )
                    ]
                }

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator
