from functools import wraps
from services.auth.contibution_roles import USER

def require_roles_with_response(response_model, *allowed_roles, unauthorized_kwargs=None):
    """
    response_model -> GraphQL Output Schema class
    allowed_roles -> roles allowed to access resolver
    """

    unauthorized_kwargs = unauthorized_kwargs or {}

    def unauthorized_response():
        fields = set(getattr(getattr(response_model, "_meta", None), "fields", {}).keys())
        response_payload = dict(unauthorized_kwargs)

        if "status_code" in fields and "status_code" not in response_payload:
            response_payload["status_code"] = 401
        if "status" in fields and "status" not in response_payload:
            response_payload["status"] = "failed"
        if "status_message" in fields and "status_message" not in response_payload:
            response_payload["status_message"] = "Unauthorized"

        return response_model(**response_payload)

    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")

            # No user
            if not user:
                return unauthorized_response()

            user_roles = user.get("roles", [])

            # Role not allowed
            role_patterns = allowed_roles or (USER,)
            if not any(role in user_roles for role in role_patterns):
                return unauthorized_response()

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator
 