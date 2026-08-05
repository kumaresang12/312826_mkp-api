import graphene
from graphene.types.generic import GenericScalar


class RecordStatus(graphene.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class HierarchyNodeFilters(graphene.InputObjectType):
    """Generic filter input for hierarchy nodes"""
    name_contains = graphene.String(description="Filter nodes where name contains this text (case-insensitive)")
    slug_contains = graphene.String(description="Filter nodes where slug contains this text")
    depth_min = graphene.Int(description="Minimum depth level (inclusive)")
    depth_max = graphene.Int(description="Maximum depth level (inclusive)")
    parent_ids = graphene.List(graphene.Int, description="Filter nodes by parent IDs")
    statuses = graphene.List(graphene.String, description="Filter by status values (e.g., ['active', 'archived'])")
    created_after = graphene.String(description="Filter nodes created after this date (ISO format)")
    created_before = graphene.String(description="Filter nodes created before this date (ISO format)")
    metadata_key = graphene.String(description="Filter nodes that have this metadata key")
    metadata_value = graphene.String(description="Filter nodes where metadata contains this value (JSON string match)")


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
    is_active = graphene.Boolean()
    is_enabled = graphene.Boolean()
    icon = graphene.String()
    created_by = graphene.String()
    created_at = graphene.String()
    updated_at = graphene.String()
    archived_at = graphene.String()
    associated_children = graphene.List(graphene.Int, description="List of all descendant node IDs (children, grandchildren, etc.)")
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
    tree_json = GenericScalar()  # Complete tree as JSON - all levels automatically


class NodeChildrenResponse(graphene.ObjectType):
    """Response for node children query"""
    status_code = graphene.Int()
    status_message = graphene.String()
    node = graphene.Field(HierarchyNodeType)
    children_json = GenericScalar()  # Children as JSON with all nested levels


class NodeAttachedEntitiesResponse(graphene.ObjectType):
    """Response for node attached entities query"""
    status_code = graphene.Int()
    status_message = graphene.String()
    node = graphene.Field(HierarchyNodeType)
    attached_entities = graphene.List(AttachedEntityType)

