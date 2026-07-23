import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.tenantService as service
from schemas.graphql.tenantInputSchema import CreateTenantInput
from schemas.graphql.tenantTypeSchema import TenantMutationResponseType, TenantType


class CreateTenant(graphene.Mutation):
	class Arguments:
		input = CreateTenantInput(required=True)

	Output = TenantMutationResponseType

	async def mutate(self, info, input):
		# Validate max_depth per business rule (1..9)
		max_depth = input.get("max_depth", 9)
		if max_depth is None:
			max_depth = 9
		if max_depth < 1 or max_depth > 9:
			return TenantMutationResponseType(
				status_code=400,
				status_message="Failed: INVALID_MAX_DEPTH",
				data=None,
			)

		# Validate required fields
		code = (input.get("code") or "").strip()
		name = (input.get("name") or "").strip()
		if not code or not name:
			return TenantMutationResponseType(
				status_code=400,
				status_message="Failed: code and name are required",
				data=None,
			)

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return TenantMutationResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		payload = {
			"code": code,
			"name": name,
			"description": input.get("description"),
			"max_depth": max_depth,
			"created_by": input.get("created_by"),
		}

		try:
			row = await service.create_tenant(pool, payload)
		except asyncpg.exceptions.UniqueViolationError:
			return TenantMutationResponseType(
				status_code=409,
				status_message="Failed: TENANT_CODE_ALREADY_EXISTS",
				data=None,
			)
		except asyncpg.exceptions.CheckViolationError as e:
			return TenantMutationResponseType(
				status_code=400,
				status_message=f"Failed: constraint violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return TenantMutationResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		return TenantMutationResponseType(
			status_code=200,
			status_message="Success",
			data=TenantType(**row) if row else None,
		)


class UpdateTenant(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		input = UpdateTenantInput(required=True)

	Output = TenantMutationResponseType

	async def mutate(self, info, tenant_code, input):
		tenant_code = (tenant_code or "").strip()
		if not tenant_code:
			return TenantMutationResponseType(
				status_code=400,
				status_message="Failed: tenantCode is required",
				data=None,
			)

		# Build partial-update payload from provided fields only
		payload = {}
		if "name" in input:
			name = (input.get("name") or "").strip()
			if not name:
				return TenantMutationResponseType(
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
				return TenantMutationResponseType(
					status_code=400,
					status_message="Failed: INVALID_MAX_DEPTH",
					data=None,
				)
			payload["max_depth"] = max_depth

		if "updated_by" in input:
			payload["updated_by"] = input.get("updated_by")

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return TenantMutationResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		try:
			row = await service.update_tenant_by_code(pool, tenant_code, payload)
		except asyncpg.exceptions.CheckViolationError as e:
			return TenantMutationResponseType(
				status_code=400,
				status_message=f"Failed: constraint violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return TenantMutationResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		if not row:
			return TenantMutationResponseType(
				status_code=404,
				status_message="Failed: TENANT_NOT_FOUND",
				data=None,
			)

		return TenantMutationResponseType(
			status_code=200,
			status_message="Success",
			data=TenantType(**row),
		)


class TenantMutation(graphene.ObjectType):
	create_tenant = CreateTenant.Field()
