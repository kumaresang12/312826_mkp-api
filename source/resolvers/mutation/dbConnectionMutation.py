import graphene
from services.dbConnectionService import verify_db_operations
from schemas.graphql.dbConnectionInputSchema import DBConnectionInput
from schemas.graphql.dbConnectionTypeSchema import DBConnectionResponseType


class VerifyDBConnection(graphene.Mutation):
    class Arguments:
        input = DBConnectionInput(required=True)

    Output = DBConnectionResponseType

    async def mutate(self, info, input):
        print("Inside the dbconnection mutation")
        result = await verify_db_operations(dict(input))
        return DBConnectionResponseType(**result)


class DBConnectionMutation(graphene.ObjectType):
    verify_db_connection = VerifyDBConnection.Field()
