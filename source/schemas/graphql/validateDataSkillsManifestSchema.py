import graphene
from graphene.types.generic import GenericScalar


class ValidateDataSkillsManifestData(graphene.ObjectType):
    outcome = graphene.String()
    summary = graphene.String()

    findings = GenericScalar()

    inferences = graphene.String()
    riskLevel = graphene.String()

    manifestName = graphene.String()
    assetType = graphene.String()

class ValidateDataSkillsManifestOutput(graphene.ObjectType):
    data = graphene.Field(ValidateDataSkillsManifestData)
    statusCode = graphene.Int()
    statusMessage = graphene.String()
