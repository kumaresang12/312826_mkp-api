from functools import wraps
from services.auth.contibution_roles import USER

def check_roles_with_response(response_model, *allowed_roles):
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


 
