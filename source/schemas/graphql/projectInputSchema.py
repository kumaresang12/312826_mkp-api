import graphene
from graphene.types.datetime import DateTime


class ProjectType(graphene.ObjectType):
    project_id = graphene.Int()
    project_name = graphene.String()
    project_description = graphene.String()
    project_owner = graphene.String()
    created_on = DateTime()
    updated_on = DateTime()
    created_by = graphene.String()
    updated_by = graphene.String()
    is_active = graphene.Boolean()
    budget_allocated = graphene.Float()


class ProjectCreateInput(graphene.InputObjectType):
    project_name = graphene.String(required=True)
    project_description = graphene.String()
    project_owner = graphene.String()
    created_on = DateTime()
    updated_on = DateTime()
    created_by = graphene.String()
    updated_by = graphene.String()
    is_active = graphene.Boolean()
    budget_allocated = graphene.Float()
