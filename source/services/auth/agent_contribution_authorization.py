from  functools import wraps
from services.auth.contibution_roles import USER

def check_roles_with_response(response_model, *allowed_roles, unauthorized_kwargs=None):
    unauthorized_kwargs = unauthorized_kwargs or {}
    def unauthorized_response():
        return response_model(
            status_code=401,
            status_message="Unauthorized",
            **unauthorized_kwargs
        )
    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")
            if not user:
                return unauthorized_response()
            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)
            if not any(role in user_roles for role in role_patterns):
                return unauthorized_response()
            return await resolver(root, info, **kwargs)
        return wrapper
    return decorator

def check_roles_with_manifest_response(response_model, *allowed_roles, unauthorized_kwargs=None):
    unauthorized_kwargs = unauthorized_kwargs or {}
    def unauthorized_response():
        return response_model(
            **unauthorized_kwargs
        )
    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")
            if not user:
                return unauthorized_response()
            user_roles = user.get("roles", [])
            role_patterns = allowed_roles or (USER,)
            if not any(role in user_roles for role in role_patterns):
                return unauthorized_response()
            return await resolver(root, info, **kwargs)
        return wrapper
    return decorator