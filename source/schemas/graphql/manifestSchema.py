import graphene
from graphene.types.generic import GenericScalar


class ManifestValidationInput(graphene.InputObjectType):
    manifest = graphene.String(required=True)
    format = graphene.String(required=True)  # YAML | JSON
    k8sVersion = graphene.String()
    replacePlaceholders = graphene.Boolean()
    repourl = graphene.String()
    branchName = graphene. String()

class ManifestGenerationResponse(graphene.ObjectType):
    isValid = graphene.Boolean()
    validationErrors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    analysis = graphene.String()
    recommendations = graphene.List(graphene.String)
    crdGenerated = graphene.Boolean()
    kubernetesVersion = graphene.String()
    kubernetesManifests = GenericScalar()
    generatedFiles = graphene.List(graphene.String)
    k8sValidation = GenericScalar()
    generationMethod = graphene.String()
