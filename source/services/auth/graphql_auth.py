# services/auth/graphql_auth.py

from graphql import GraphQLError

def graphql_require_auth(info):
    user = info.context.get("user")
    if not user:
        raise GraphQLError("Unauthenticated")
    return user

def graphql_require_role(info, allowed_roles):
    user = graphql_require_auth(info)

    if not any(role in user.get("roles", []) for role in allowed_roles):
        raise GraphQLError("Unauthorized")

    return user
