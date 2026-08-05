import graphene

from schemas.graphql.hierarchyNodeTypeSchema import HierarchyNodeCreateType


class UpdateNodeResponseType(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()
	data = graphene.Field(HierarchyNodeCreateType)
