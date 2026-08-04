import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.hierarchyNodeService as service
import services.tenantHierarchyService as tenant_hierarchy_service
from schemas.graphql.hierarchyNodeInputSchema import CreateNodeInput
from schemas.graphql.hierarchyNodeTypeSchema import (
	HierarchyNodeMutationResponseType,
	HierarchyNodeType,
)


class CreateNode(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		input = CreateNodeInput(required=True)

	Output = HierarchyNodeMutationResponseType

	async def mutate(self, info, tenant_code, input):
		# Validate required inputs
		tenant_code = (tenant_code or "").strip()
		name = (input.get("name") or "").strip()
		slug = (input.get("slug") or "").strip()
		if not tenant_code or not name or not slug:
			return HierarchyNodeMutationResponseType(
				status_code=400,
				status_message="Failed: tenantCode, name and slug are required",
				data=None,
			)

		parent_id_raw = input.get("parent_id")
		parent_id = None
		if parent_id_raw is not None and str(parent_id_raw).strip() != "":
			try:
				parent_id = int(parent_id_raw)
			except (TypeError, ValueError):
				return HierarchyNodeMutationResponseType(
					status_code=400,
					status_message="Failed: parentId must be a numeric id",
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
			# 1. Resolve active tenant by code
			tenant = await service.get_active_tenant_by_code(pool, tenant_code)
			if not tenant:
				return HierarchyNodeMutationResponseType(
					status_code=404,
					status_message="Failed: TENANT_NOT_FOUND",
					data=None,
				)

			# 2. Resolve parent (if any) and compute depth
			if parent_id is None:
				depth = 1
			else:
				parent = await service.get_active_node(pool, tenant["id"], parent_id)
				if not parent:
					return HierarchyNodeMutationResponseType(
						status_code=404,
						status_message="Failed: PARENT_NODE_NOT_FOUND",
						data=None,
					)
				depth = parent["depth"] + 1

			# 3. Enforce tenant max_depth
			if depth > tenant["max_depth"]:
				return HierarchyNodeMutationResponseType(
					status_code=400,
					status_message="Failed: MAX_DEPTH_EXCEEDED",
					data=None,
				)

			payload = {
				"tenant_id": tenant["id"],
				"parent_id": parent_id,
				"name": name,
				"slug": slug,
				"description": input.get("description"),
				"depth": depth,
				"sort_order": input.get("sort_order", 0) or 0,
				"metadata": input.get("metadata"),
				"created_by": input.get("created_by"),
			}

			row = await service.create_hierarchy_node(pool, payload)

		except asyncpg.exceptions.UniqueViolationError:
			# Triggered by uq_active_root_slug / uq_active_sibling_slug partial indexes
			return HierarchyNodeMutationResponseType(
				status_code=409,
				status_message="Failed: DUPLICATE_SIBLING_SLUG",
				data=None,
			)
		except asyncpg.exceptions.CheckViolationError as e:
			return HierarchyNodeMutationResponseType(
				status_code=400,
				status_message=f"Failed: constraint violation ({e.constraint_name})",
				data=None,
			)
		except asyncpg.exceptions.ForeignKeyViolationError as e:
			return HierarchyNodeMutationResponseType(
				status_code=400,
				status_message=f"Failed: foreign key violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return HierarchyNodeMutationResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

			return HierarchyNodeMutationResponseType(
				status_code=200,
				status_message="Success",
				data=HierarchyNodeType(**row) if row else None,
			)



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


					class HierarchyNodeMutation(graphene.ObjectType):
						create_node = CreateNode.Field()
						enable_tree_node = EnableTreeNode.Field()
						disable_tree_node = DisableTreeNode.Field()
