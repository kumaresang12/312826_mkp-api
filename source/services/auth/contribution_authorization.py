from functools import wraps
from services.auth.contibution_roles import USER
from schemas.graphql.saveContributionSchema import SaveContributionOutputSchema
from schemas.graphql.saveMcpContributionSchema import SaveMcpContributionOutput, SaveMcpContributionData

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

            print(user, "user in auth")

            #user_roles = user.get("roles", [])
            # Extract roles from the 'marketplace-web-core' client inside resource_access
            resource_access = user.get("resource_access", {})
            web_core_access = resource_access.get("marketplace-web-core", {})
            user_roles = web_core_access.get("roles", [])

            # Role not allowed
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


def require_save_contribution_roles(*allowed_roles):
    def decorator(resolver):
        @wraps(resolver)
        async def wrapper(root, info, **kwargs):
            user = info.context.get("user")
            user_roles = user.get("roles", []) if user else []

            role_patterns = allowed_roles or (USER,)
            if not user or not any(role in user_roles for role in role_patterns):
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
            if not user or not any(role in user_roles for role in role_patterns):
                return SaveMcpContributionOutput(
                    status="failed",
                    status_message="Unauthorized",
                    data=SaveMcpContributionData(mcp_details=[]),
                )

            return await resolver(root, info, **kwargs)

        return wrapper

    return decorator

 