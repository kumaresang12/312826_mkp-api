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


class TenantMutation(graphene.ObjectType):
	create_tenant = CreateTenant.Field()

