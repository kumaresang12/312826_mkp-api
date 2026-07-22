import graphene
from graphene.types.generic import GenericScalar


class RecordStatus(graphene.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class AttachedEntityType(graphene.ObjectType):
    id = graphene.Int()
    owner_service = graphene.String()
    entity_type = graphene.String()
    entity_id = graphene.String()
    relation_metadata = GenericScalar()
    attached_by = graphene.String()
    attached_at = graphene.String()


class HierarchyNodeType(graphene.ObjectType):
    id = graphene.Int()
    name = graphene.String()
    slug = graphene.String()
    description = graphene.String()
    depth = graphene.Int()
    sort_order = graphene.Int()
    status = graphene.String()
    metadata = GenericScalar()
    created_by = graphene.String()
    created_at = graphene.String()
    updated_at = graphene.String()
    archived_at = graphene.String()
    children = graphene.List(lambda: HierarchyNodeType)
    attached_entities = graphene.List(AttachedEntityType)


class TenantType(graphene.ObjectType):
    id = graphene.Int()
    code = graphene.String()
    name = graphene.String()
    description = graphene.String()
    max_depth = graphene.Int()
    status = graphene.String()
    created_by = graphene.String()
    created_at = graphene.String()
    updated_at = graphene.String()


class TenantTreeResponse(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    tenant = graphene.Field(TenantType)
    roots = graphene.List(HierarchyNodeType)


class NodeChildrenResponse(graphene.ObjectType):
    """Response for node children query"""
    status_code = graphene.Int()
    status_message = graphene.String()
    node = graphene.Field(HierarchyNodeType)
    children = graphene.List(HierarchyNodeType)


class NodeAttachedEntitiesResponse(graphene.ObjectType):
    """Response for node attached entities query"""
    status_code = graphene.Int()
    status_message = graphene.String()
    node = graphene.Field(HierarchyNodeType)
    attached_entities = graphene.List(AttachedEntityType)
