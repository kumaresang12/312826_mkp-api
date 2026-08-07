import graphene

from schemas.graphql.tenantTypeSchema import TenantType


class UpdateTenantResponseType(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()
	data = graphene.Field(TenantType)
