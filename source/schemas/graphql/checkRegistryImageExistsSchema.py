import graphene
from graphene.types.generic import GenericScalar


class CheckImageExistsOutput(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Boolean()
