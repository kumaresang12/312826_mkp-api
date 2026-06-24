import graphene
from graphene.types.generic import GenericScalar


class AppConfigSecretstoreType(graphene.ObjectType):
    id = graphene.Int()
    config_type = graphene.String()
    config_name = graphene.String()
    config_data = GenericScalar()
    is_active = graphene.Boolean()
    created_at = graphene.String()
    updated_at = graphene.String()


class AppConfigSecretstoreCreateInput(graphene.InputObjectType):
    config_type = graphene.String(required=True)
    config_name = graphene.String(required=True)
    config_data = GenericScalar(required=True)
    is_active = graphene.Boolean()


class AppConfigSecretstoreUpdateInput(graphene.InputObjectType):
    config_type = graphene.String()
    config_name = graphene.String()
    config_data = GenericScalar()
    is_active = graphene.Boolean()
