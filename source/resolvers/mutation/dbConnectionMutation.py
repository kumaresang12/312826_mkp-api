import graphene
from services.dbConnectionService import verify_db_operations
from schemas.graphql.dbConnectionInputSchema import DBConnectionInput
from schemas.graphql.dbConnectionTypeSchema import DBConnectionResponseType
from services.auth.contibution_roles import ADMIN
from functools import wraps

def check_roles_for_dbverify(response_model, *allowed_roles):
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
                    statusCode=401,
                    status="Unauthorized",
                    details=[]

                )

            user_roles = user.get("roles", [])

            # Role not allowed
            role_patterns = allowed_roles or (USER,)
            if not any(role in user_roles for role in role_patterns):
                return response_model(
                    statusCode=401,
                    status="Unauthorized",
                    details=[]
                )

            return await resolver(root, info, **kwargs)

        return wrapper
    return decorator

class VerifyDBConnection(graphene.Mutation):
    class Arguments:
        input = DBConnectionInput(required=True)

    Output = DBConnectionResponseType

    @check_roles_for_dbverify(DBConnectionResponseType, ADMIN)
    async def mutate(self, info, input):
        print("Inside the dbconnection mutation")
        result = await verify_db_operations(dict(input))
        return DBConnectionResponseType(**result)


class DBConnectionMutation(graphene.ObjectType):
    verify_db_connection = VerifyDBConnection.Field()
