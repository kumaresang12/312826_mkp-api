import graphene

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.hierarchyNodeService as service
import services.tenantHierarchyService as tenant_hierarchy_service
from schemas.graphql.hierarchyNodeTypeSchema import HierarchyNodeMutationResponseType


class EnableTreeNode(graphene.Mutation):
    class Arguments:
        tenant_code = graphene.String(required=True)
        node_id = graphene.Int(required=True)
        updated_by = graphene.String()

    Output = HierarchyNodeMutationResponseType

    async def mutate(self, info, tenant_code, node_id, updated_by=None):
        # Validate inputs
        tenant_code = (tenant_code or "").strip()
        if not tenant_code:
            return HierarchyNodeMutationResponseType(
                status_code=400,
                status_message="Failed: tenantCode is required",
                data=None,
            )

        if not node_id or not isinstance(node_id, int):
            return HierarchyNodeMutationResponseType(
                status_code=400,
                status_message="Failed: nodeId must be a valid integer",
                data=None,
            )

        pool = await get_db_pool()
        if isinstance(pool, DBConnectionError):
            return HierarchyNodeMutationResponseType(
                status_code=500,
                status_message=f"Failed: {pool.error}",
                data=None,
            )

        try:
            # Get tenant
            tenant = await service.get_active_tenant_by_code(pool, tenant_code)
            if not tenant:
                return HierarchyNodeMutationResponseType(
                    status_code=404,
                    status_message="Failed: TENANT_NOT_FOUND",
                    data=None,
                )

            # Enable the node
            result = await tenant_hierarchy_service.enable_tree_node(
                pool, tenant["id"], node_id, updated_by
            )

            # Check for errors
            if "error" in result:
                return HierarchyNodeMutationResponseType(
                    status_code=404 if result["error"] == "NODE_NOT_FOUND" else 500,
                    status_message=f"Failed: {result['message']}",
                    data=None,
                )

            enabled_id = result.get("enabled_node_id")
            message = f"Success: Node ID {enabled_id} enabled"

            return HierarchyNodeMutationResponseType(
                status_code=200,
                status_message=message,
                data=None,
            )

        except Exception as e:
            return HierarchyNodeMutationResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=None,
            )


class DisableTreeNode(graphene.Mutation):
    class Arguments:
        tenant_code = graphene.String(required=True)
        node_id = graphene.Int(required=True)
        updated_by = graphene.String()

    Output = HierarchyNodeMutationResponseType

    async def mutate(self, info, tenant_code, node_id, updated_by=None):
        # Validate inputs
        tenant_code = (tenant_code or "").strip()
        if not tenant_code:
            return HierarchyNodeMutationResponseType(
                status_code=400,
                status_message="Failed: tenantCode is required",
                data=None,
            )

        if not node_id or not isinstance(node_id, int):
            return HierarchyNodeMutationResponseType(
                status_code=400,
                status_message="Failed: nodeId must be a valid integer",
                data=None,
            )

        pool = await get_db_pool()
        if isinstance(pool, DBConnectionError):
            return HierarchyNodeMutationResponseType(
                status_code=500,
                status_message=f"Failed: {pool.error}",
                data=None,
            )

        try:
            # Get tenant
            tenant = await service.get_active_tenant_by_code(pool, tenant_code)
            if not tenant:
                return HierarchyNodeMutationResponseType(
                    status_code=404,
                    status_message="Failed: TENANT_NOT_FOUND",
                    data=None,
                )

            # Disable the node and its children
            result = await tenant_hierarchy_service.disable_tree_node(
                pool, tenant["id"], node_id, updated_by
            )

            # Check for errors
            if "error" in result:
                return HierarchyNodeMutationResponseType(
                    status_code=404 if result["error"] == "NODE_NOT_FOUND" else 500,
                    status_message=f"Failed: {result['message']}",
                    data=None,
                )

            # Get disabled node IDs
            disabled_ids = result.get("disabled_node_ids", [])
            descendants_count = result.get("descendants_disabled_count", 0)

            # Format the IDs as a string
            disabled_ids_str = ", ".join(map(str, disabled_ids))

            message = f"Success: Node(s) disabled - IDs: [{disabled_ids_str}]"
            if descendants_count > 0:
                message += f" (including {descendants_count} descendant(s))"

            return HierarchyNodeMutationResponseType(
                status_code=200,
                status_message=message,
                data=None,
            )

        except Exception as e:
            return HierarchyNodeMutationResponseType(
                status_code=500,
                status_message=f"Failed: {str(e)}",
                data=None,
            )


class ActivateNodeMutation(graphene.ObjectType):
    enable_tree_node = EnableTreeNode.Field()
    disable_tree_node = DisableTreeNode.Field()

