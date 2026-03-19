import graphene

class ValidateContributionAgentResult(graphene.ObjectType):
    validation_id = graphene.Int()
    validator_name = graphene.String()

class ValidateContributionResponseSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    contribution_id = graphene.String()
    compliance_checks = graphene.List(ValidateContributionAgentResult)