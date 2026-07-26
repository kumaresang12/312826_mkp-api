import graphene

from schemas.graphql.hierarchyNodeTypeSchema import HierarchyNodeType


class UpdateNodeResponseType(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()
	data = graphene.Field(HierarchyNodeType)
