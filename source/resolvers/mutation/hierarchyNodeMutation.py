import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.hierarchyNodeService as service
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


class HierarchyNodeMutation(graphene.ObjectType):
	create_node = CreateNode.Field()
