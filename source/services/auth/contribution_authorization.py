from functools import wraps

def require_roles_with_response(response_model, *allowed_roles):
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
                    data=[]
                )

            user_roles = user.get("roles", [])

            # Role not allowed
            if not any(role in user_roles for role in allowed_roles):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=[]
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator