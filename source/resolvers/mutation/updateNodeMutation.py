import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.updateNodeService as service
from schemas.graphql.updateNodeInputSchema import UpdateNodeInput
from schemas.graphql.updateNodeTypeSchema import UpdateNodeResponseType
from schemas.graphql.hierarchyNodeTypeSchema import HierarchyNodeCreateType


class UpdateNodeMutation(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		node_id = graphene.ID(required=True)
		input = UpdateNodeInput(required=True)

	Output = UpdateNodeResponseType

	async def mutate(self, info, tenant_code, node_id, input):
		# Validate identifiers
		tenant_code = (tenant_code or "").strip()
		if not tenant_code:
			return UpdateNodeResponseType(
				status_code=400,
				status_message="Failed: tenantCode is required",
				data=None,
			)

		try:
			node_id_int = int(node_id)
		except (TypeError, ValueError):
			return UpdateNodeResponseType(
				status_code=400,
				status_message="Failed: nodeId must be a numeric id",
				data=None,
			)

		# Build partial-update payload from provided fields only
		payload = {}

		if "name" in input:
			name = (input.get("name") or "").strip()
			if not name:
				return UpdateNodeResponseType(
					status_code=400,
					status_message="Failed: name cannot be empty",
					data=None,
				)
			payload["name"] = name

		if "slug" in input:
			slug = (input.get("slug") or "").strip()
			if not slug:
				return UpdateNodeResponseType(
					status_code=400,
					status_message="Failed: slug cannot be empty",
					data=None,
				)
			payload["slug"] = slug

		if "description" in input:
			payload["description"] = input.get("description")

		if "icon" in input:
			payload["icon"] = input.get("icon")

		if "sort_order" in input:
			sort_order = input.get("sort_order")
			if sort_order is None:
				return UpdateNodeResponseType(
					status_code=400,
					status_message="Failed: sortOrder cannot be null",
					data=None,
				)
			payload["sort_order"] = sort_order

		if "metadata" in input:
			payload["metadata"] = input.get("metadata")

		if "updated_by" in input:
			payload["updated_by"] = input.get("updated_by")

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return UpdateNodeResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		try:
			# Resolve active tenant by code (per design doc: never expose cross-tenant ids)
			tenant = await service.get_active_tenant_by_code(pool, tenant_code)
			if not tenant:
				return UpdateNodeResponseType(
					status_code=404,
					status_message="Failed: TENANT_NOT_FOUND",
					data=None,
				)

			row = await service.update_active_node(pool, tenant["id"], node_id_int, payload)

		except asyncpg.exceptions.UniqueViolationError:
			return UpdateNodeResponseType(
				status_code=409,
				status_message="Failed: DUPLICATE_SIBLING_SLUG",
				data=None,
			)
		except asyncpg.exceptions.CheckViolationError as e:
			return UpdateNodeResponseType(
				status_code=400,
				status_message=f"Failed: constraint violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return UpdateNodeResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		if not row:
			return UpdateNodeResponseType(
				status_code=404,
				status_message="Failed: NODE_NOT_FOUND",
				data=None,
			)

		return UpdateNodeResponseType(
			status_code=200,
			status_message="Success",
			data=HierarchyNodeCreateType(**row),
		)
