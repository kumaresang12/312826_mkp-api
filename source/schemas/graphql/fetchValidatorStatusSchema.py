import graphene
from graphene.types.datetime import DateTime

class ValidatorStatusModel(graphene.ObjectType):
    validation_id = graphene.Int()
    validator_id = graphene.Int()
    validator_name = graphene.String()
    validator_status = graphene.String()
    updated_at = DateTime()

class ValidatorContributionModel(graphene.ObjectType):
    agent_id = graphene.Int()
    name = graphene.String()
    branch = graphene.String()
    validators = graphene.List(ValidatorStatusModel)

class FetchValidatorStatusOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(ValidatorContributionModel)