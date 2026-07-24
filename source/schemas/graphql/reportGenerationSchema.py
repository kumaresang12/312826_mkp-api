import graphene
from graphene.types.generic import GenericScalar


class ReportGenerationOutput(graphene.ObjectType):
    statusCode = graphene.Int()
    statusMessage = graphene.String()
    report = GenericScalar()
    reportName = graphene.String()
