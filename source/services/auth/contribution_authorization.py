from functools import wraps
import re
from services.auth.contibution_roles import USER
from schemas.graphql.saveContributionSchema import SaveContributionOutputSchema
from schemas.graphql.saveMcpContributionSchema import SaveMcpContributionOutput, SaveMcpContributionData


def _match_role_pattern(user_roles, role_pattern: str) -> bool:
    return any(
        isinstance(user_role, str) and re.search(role_pattern, user_role)
        for user_role in (user_roles or [])
    )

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
            role_patterns = allowed_roles or (USER,)
            if not any(_match_role_pattern(user_roles, pattern) for pattern in role_patterns):
                return response_model(
                    status_code=401,
                    status_message="Unauthorized",
                    data=[]
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator


def require_save_contribution_roles(*allowed_roles):
    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")
            user_roles = user.get("roles", []) if user else []

            role_patterns = allowed_roles or (USER,)
            if not user or not any(_match_role_pattern(user_roles, pattern) for pattern in role_patterns):
                return SaveContributionOutputSchema(
                    status_code=401,
                    status_message="Unauthorized",
                    status_details="Unauthorized",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None,
                )

            return await resolver(root, info, **kwargs)

        return wrapper

    return decorator


def require_save_mcp_contribution_roles(*allowed_roles):
    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")
            user_roles = user.get("roles", []) if user else []

            role_patterns = allowed_roles or (USER,)
            if not user or not any(_match_role_pattern(user_roles, pattern) for pattern in role_patterns):
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message="Unauthorized",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            return await resolver(root, info, **kwargs)

        return wrapper

    return decorator

