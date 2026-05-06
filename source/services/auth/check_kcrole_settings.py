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
    """For addVectorConfig type response"""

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

