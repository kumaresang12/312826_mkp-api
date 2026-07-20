import graphene
class ValidationReportInput(graphene.InputObjectType):
    contribution_id = graphene.String(required=True)