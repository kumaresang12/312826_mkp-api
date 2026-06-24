import graphene
import services.deptDetailsService as service
from connector.database.postgresConnector import get_db_pool
from schemas.graphql.deptDetailsOutputSchema import DeptDetails as DeptDetailsResponse
from schemas.graphql.deptDetailsInputSchema import DeptDetailsInputSchema

class DeptDetailsQuery(graphene.ObjectType):

    deptdetails = graphene.Field(
        DeptDetailsResponse,
        input=DeptDetailsInputSchema(required=True)
    )

    async def resolve_deptdetails(self, info, input):
        pool = await get_db_pool()
        department_name = input.department_name

        data = await service.get_dept_details(pool, department_name)

        if not data:
            return DeptDetailsResponse(
                status=404,
                status_message="Failed",
                data=None
            )

        return DeptDetailsResponse(
            status=200,
            status_message="Success",
            data=data
        )

