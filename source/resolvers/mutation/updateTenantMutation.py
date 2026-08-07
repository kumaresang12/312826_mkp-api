import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.updateTenantService as service
from schemas.graphql.updateTenantInputSchema import UpdateTenantInput
from schemas.graphql.updateTenantTypeSchema import UpdateTenantResponseType
from schemas.graphql.tenantTypeSchema import TenantType


class UpdateTenantMutation(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		input = UpdateTenantInput(required=True)

	Output = UpdateTenantResponseType

	async def mutate(self, info, tenant_code, input):
		tenant_code = (tenant_code or "").strip()
		if not tenant_code:
			return UpdateTenantResponseType(
				status_code=400,
				status_message="Failed: tenantCode is required",
				data=None,
			)

		# Build partial-update payload from provided fields only
		payload = {}

		if "name" in input:
			name = (input.get("name") or "").strip()
			if not name:
				return UpdateTenantResponseType(
					status_code=400,
					status_message="Failed: name cannot be empty",
					data=None,
				)
			payload["name"] = name

		if "description" in input:
			payload["description"] = input.get("description")

		if "max_depth" in input:
			max_depth = input.get("max_depth")
			if max_depth is None or max_depth < 1 or max_depth > 9:
				return UpdateTenantResponseType(
					status_code=400,
					status_message="Failed: INVALID_MAX_DEPTH",
					data=None,
				)
			payload["max_depth"] = max_depth

		if "updated_by" in input:
			payload["updated_by"] = input.get("updated_by")

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return UpdateTenantResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		try:
			row = await service.update_tenant_by_code(pool, tenant_code, payload)
		except asyncpg.exceptions.CheckViolationError as e:
			return UpdateTenantResponseType(
				status_code=400,
				status_message=f"Failed: constraint violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return UpdateTenantResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		if not row:
			return UpdateTenantResponseType(
				status_code=404,
				status_message="Failed: TENANT_NOT_FOUND",
				data=None,
			)

		return UpdateTenantResponseType(
			status_code=200,
			status_message="Success",
			data=TenantType(**row),
		)
