import graphene
from schemas.graphql.complianceCheckInputSchema import ComplianceCheckType


class ComplianceCheckResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(ComplianceCheckType)


class ComplianceCheckListResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(ComplianceCheckType)


class ComplianceCheckMutationResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.String()

