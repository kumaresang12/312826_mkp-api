import graphene
from graphene import ObjectType

class ManifestAnalysisResponse(ObjectType):
    """
    Response model for manifest analysis results
    """
    is_valid = graphene.Boolean()
    validation_errors = graphene.List(graphene.String)
    warnings = graphene.List(graphene.String)
    analysis = graphene.String()
    recommendations = graphene.List(graphene.String)
    crd_generated = graphene.Boolean(default_value=False)
    kubernetes_version = graphene.String()
    kubernetes_manifests = graphene.JSONString()
    generated_files = graphene.List(graphene.String)