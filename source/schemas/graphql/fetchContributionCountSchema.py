import graphene
from graphene.types.generic import GenericScalar

class StatusCountModel(graphene.ObjectType):
    status = graphene.String()
    count = graphene.Int()

class FetchContributioCountOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    total_count = graphene.Int(default_value=0)
    data = graphene.List(StatusCountModel)
