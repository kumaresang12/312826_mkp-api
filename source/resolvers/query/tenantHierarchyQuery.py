import graphene

from connector.database.postgresConnector import get_db_pool
import services.tenantHierarchyService as service

from schemas.graphql.tenantHierarchySchema import (
    TenantType,
    TenantTreeResponse,
    RecordStatus,
    HierarchyNodeType,
    NodeChildrenResponse,
    NodeAttachedEntitiesResponse,
    HierarchyNodeFilters,
)

from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR, REVIEWER


class TenantHierarchyQuery(graphene.ObjectType):
    get_tenant = graphene.Field(
        TenantType,
        tenant_code=graphene.String(required=True),
    )

    list_tenants = graphene.List(
        TenantType,
        status=RecordStatus(),
    )

    get_tenant_tree = graphene.Field(
        TenantTreeResponse,
        tenant_code=graphene.String(required=True),
        include_entities=graphene.Boolean(default_value=False),
    )

    get_tenant_tree_setting = graphene.Field(
        TenantTreeResponse,
        tenant_code=graphene.String(required=True),
        include_entities=graphene.Boolean(default_value=False),
    )

    get_node = graphene.Field(
        HierarchyNodeType,
        tenant_code=graphene.String(required=True),
        node_id=graphene.Int(required=True),
    )

    get_node_children = graphene.Field(
        NodeChildrenResponse,
        tenant_code=graphene.String(required=True),
        node_id=graphene.Int(required=True),
        include_entities=graphene.Boolean(default_value=False),
    )

    get_node_attached_entities = graphene.Field(
        NodeAttachedEntitiesResponse,
        tenant_code=graphene.String(required=True),
        node_id=graphene.Int(required=True),
    )

    @require_roles_with_response(TenantType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_tenant(self, info, tenant_code):
        """
        Get a single tenant by tenant code.
        """
        try:
            pool = await get_db_pool()
            tenant = await service.get_tenant_by_code(pool, tenant_code)

            if not tenant:
                raise ValueError(f"Tenant with code '{tenant_code}' not found")

            return tenant

        except ValueError as exc:
            raise exc

        except Exception as exc:
            raise Exception(f"Failed to fetch tenant: {str(exc)}")

    @require_roles_with_response(TenantType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_list_tenants(self, info, status=None):
        """
        List all tenants, optionally filtered by status.
        """
        try:
            pool = await get_db_pool()

            # Convert enum to string if provided
            status_value = status.value if status else None

            tenants = await service.get_all_tenants(pool, status_value)
            return tenants

        except Exception as exc:
            raise Exception(f"Failed to fetch tenants: {str(exc)}")

    @require_roles_with_response(TenantTreeResponse, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_tenant_tree(self, info, tenant_code, include_entities=False):
        """
        Get complete tenant hierarchy tree with optional attached entities.

        Args:
            tenant_code: Unique tenant code
            include_entities: Whether to include attached entities in the response

        Returns:
            TenantTreeResponse with tenant info and hierarchical tree structure
        """
        try:
            pool = await get_db_pool()

            result = await service.get_tenant_tree(
                pool,
                tenant_code,
                include_entities
            )

            # Check if tenant was found
            if result.get("error") == "TENANT_NOT_FOUND":
                return TenantTreeResponse(
                    status_code=404,
                    status_message=f"Tenant with code '{tenant_code}' not found",
                    tenant=None,
                    tree_json=None,
                )

            return TenantTreeResponse(
                status_code=200,
                status_message="Success",
                tenant=result["tenant"],
                tree_json=result["roots"],  # Complete tree as JSON - no depth limit
            )

        except ValueError as exc:
            return TenantTreeResponse(
                status_code=400,
                status_message=str(exc),
                tenant=None,
                tree_json=None,
            )

        except Exception as exc:
            return TenantTreeResponse(
                status_code=500,
                status_message=f"Failed to fetch tenant tree: {str(exc)}",
                tenant=None,
                tree_json=None,
            )

    @require_roles_with_response(TenantTreeResponse, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_tenant_tree_setting(self, info, tenant_code, include_entities=False):
        """
        Get complete tenant hierarchy tree for settings view with optional attached entities.
        Filters by is_active = TRUE only (not is_enabled).

        Args:
            tenant_code: Unique tenant code
            include_entities: Whether to include attached entities in the response

        Returns:
            TenantTreeResponse with tenant info and hierarchical tree structure
        """
        try:
            pool = await get_db_pool()

            result = await service.get_tenant_tree_setting(
                pool,
                tenant_code,
                include_entities
            )

            # Check if tenant was found
            if result.get("error") == "TENANT_NOT_FOUND":
                return TenantTreeResponse(
                    status_code=404,
                    status_message=f"Tenant with code '{tenant_code}' not found",
                    tenant=None,
                    tree_json=None,
                )

            return TenantTreeResponse(
                status_code=200,
                status_message="Success",
                tenant=result["tenant"],
                tree_json=result["roots"],  # Complete tree as JSON - no depth limit
            )

        except ValueError as exc:
            return TenantTreeResponse(
                status_code=400,
                status_message=str(exc),
                tenant=None,
                tree_json=None,
            )

        except Exception as exc:
            return TenantTreeResponse(
                status_code=500,
                status_message=f"Failed to fetch tenant tree setting: {str(exc)}",
                tenant=None,
                tree_json=None,
            )

    @require_roles_with_response(HierarchyNodeType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_node(self, info, tenant_code, node_id):
        """
        Get a single hierarchy node by ID.

        Args:
            tenant_code: Unique tenant code
            node_id: Node ID to retrieve

        Returns:
            HierarchyNodeType with node data
        """
        try:
            pool = await get_db_pool()

            result = await service.get_node_by_id(pool, tenant_code, node_id)

            if result.get("error"):
                raise ValueError(result["message"])

            return result["node"]

        except ValueError as exc:
            raise exc

        except Exception as exc:
            raise Exception(f"Failed to fetch node: {str(exc)}")

    @require_roles_with_response(NodeChildrenResponse, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_node_children(self, info, tenant_code, node_id, include_entities=False):
        """
        Get direct children of a hierarchy node.

        Args:
            tenant_code: Unique tenant code
            node_id: Parent node ID
            include_entities: Whether to include attached entities for children

        Returns:
            NodeChildrenResponse with parent node and its children
        """
        try:
            pool = await get_db_pool()

            result = await service.get_node_children(
                pool, 
                tenant_code, 
                node_id,
                include_entities
            )

            if result.get("error"):
                error_code = result.get("error")
                if error_code == "TENANT_NOT_FOUND":
                    return NodeChildrenResponse(
                        status_code=404,
                        status_message=result["message"],
                        node=None,
                        children_json=None,
                    )
                elif error_code == "NODE_NOT_FOUND":
                    return NodeChildrenResponse(
                        status_code=404,
                        status_message=result["message"],
                        node=None,
                        children_json=None,
                    )
                else:
                    return NodeChildrenResponse(
                        status_code=400,
                        status_message=result["message"],
                        node=None,
                        children_json=None,
                    )

            return NodeChildrenResponse(
                status_code=200,
                status_message="Success",
                node=result["node"],
                children_json=result["children"],  # Children as JSON with all nested levels
            )

        except Exception as exc:
            return NodeChildrenResponse(
                status_code=500,
                status_message=f"Failed to fetch node children: {str(exc)}",
                node=None,
                children_json=None,
            )

    @require_roles_with_response(NodeAttachedEntitiesResponse, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_get_node_attached_entities(self, info, tenant_code, node_id):
        """
        Get all active attached entities for a hierarchy node.

        Args:
            tenant_code: Unique tenant code
            node_id: Node ID

        Returns:
            NodeAttachedEntitiesResponse with node and its attached entities
        """
        try:
            pool = await get_db_pool()

            result = await service.get_node_attached_entities(pool, tenant_code, node_id)

            if result.get("error"):
                error_code = result.get("error")
                if error_code == "TENANT_NOT_FOUND":
                    return NodeAttachedEntitiesResponse(
                        status_code=404,
                        status_message=result["message"],
                        node=None,
                        attached_entities=[],
                    )
                elif error_code == "NODE_NOT_FOUND":
                    return NodeAttachedEntitiesResponse(
                        status_code=404,
                        status_message=result["message"],
                        node=None,
                        attached_entities=[],
                    )
                else:
                    return NodeAttachedEntitiesResponse(
                        status_code=400,
                        status_message=result["message"],
                        node=None,
                        attached_entities=[],
                    )

            return NodeAttachedEntitiesResponse(
                status_code=200,
                status_message="Success",
                node=result["node"],
                attached_entities=result["attached_entities"],
            )

        except Exception as exc:
            return NodeAttachedEntitiesResponse(
                status_code=500,
                status_message=f"Failed to fetch node attached entities: {str(exc)}",
                node=None,
                attached_entities=[],
            )
