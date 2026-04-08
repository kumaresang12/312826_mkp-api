import graphene
from graphene.types.generic import GenericScalar


class K8sVersionType(graphene.ObjectType):
    supported_versions = graphene.List(graphene.String)
    latest = graphene.String()
    features_by_version = GenericScalar()
    detected_version = graphene.String()


class K8sVersionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(K8sVersionType)
