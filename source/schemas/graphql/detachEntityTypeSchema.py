import graphene

from schemas.graphql.attachedEntityTypeSchema import AttachedEntityType


class DetachEntityResponseType(graphene.ObjectType):
	status_code = graphene.Int()
	status_message = graphene.String()
	data = graphene.Field(AttachedEntityType)
