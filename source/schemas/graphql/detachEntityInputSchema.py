import graphene


class DetachEntityInput(graphene.InputObjectType):
	detached_by = graphene.String()
