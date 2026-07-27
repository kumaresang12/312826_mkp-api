import graphene
from graphene.types.generic import GenericScalar


class AppConfigType(graphene.ObjectType):
    id = graphene.Int()
    config_type = graphene.String()
    config_name = graphene.String()
    config_data = GenericScalar()
    secret_data = GenericScalar()
    secret_name = graphene.String()
    is_active = graphene.Boolean()
    created_at = graphene.String()
    updated_at = graphene.String()


class AppConfigTypeWithoutSecret(graphene.ObjectType):
    id = graphene.Int()
    config_type = graphene.String()
    config_name = graphene.String()
    config_data = GenericScalar()
    secret_name = graphene.String()
    is_active = graphene.Boolean()
    created_at = graphene.String()
    updated_at = graphene.String()


class AppConfigCreateInput(graphene.InputObjectType):
    config_type = graphene.String(required=True)
    config_name = graphene.String(required=True)
    config_data = GenericScalar(required=True)
    secret_data = GenericScalar()
    is_active = graphene.Boolean()


class AppConfigUpdateInput(graphene.InputObjectType):
    config_type = graphene.String()
    config_name = graphene.String()
    config_data = GenericScalar()
    secret_data = GenericScalar()
    is_active = graphene.Boolean()
