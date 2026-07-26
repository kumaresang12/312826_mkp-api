import graphene

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.detachEntityService as service
from schemas.graphql.detachEntityInputSchema import DetachEntityInput
from schemas.graphql.detachEntityTypeSchema import DetachEntityResponseType
from schemas.graphql.attachedEntityTypeSchema import AttachedEntityType


class DetachEntityMutation(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		attachment_id = graphene.ID(required=True)
		input = DetachEntityInput()

	Output = DetachEntityResponseType

	async def mutate(self, info, tenant_code, attachment_id, input=None):
		# Validate identifiers
		tenant_code = (tenant_code or "").strip()
		if not tenant_code:
			return DetachEntityResponseType(
				status_code=400,
				status_message="Failed: tenantCode is required",
				data=None,
			)

		try:
			attachment_id_int = int(attachment_id)
		except (TypeError, ValueError):
			return DetachEntityResponseType(
				status_code=400,
				status_message="Failed: attachmentId must be a numeric id",
				data=None,
			)

		detached_by = None
		if input is not None and "detached_by" in input:
			detached_by = input.get("detached_by")

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return DetachEntityResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		try:
			# 1. Resolve active tenant by code (never expose cross-tenant ids)
			tenant = await service.get_active_tenant_by_code(pool, tenant_code)
			if not tenant:
				return DetachEntityResponseType(
					status_code=404,
					status_message="Failed: TENANT_NOT_FOUND",
					data=None,
				)

			# 2. Attempt soft-detach on the active attachment
			row = await service.detach_entity(
				pool, tenant["id"], attachment_id_int, detached_by
			)

			# 3. Distinguish not-found vs already-detached when nothing was updated
			if row is None:
				state = await service.get_attachment_detached_state(
					pool, tenant["id"], attachment_id_int
				)
				if state == "NOT_FOUND":
					return DetachEntityResponseType(
						status_code=404,
						status_message="Failed: ATTACHMENT_NOT_FOUND",
						data=None,
					)
				# Row exists but detached_at is already set
				return DetachEntityResponseType(
					status_code=409,
					status_message="Failed: ENTITY_ALREADY_DETACHED",
					data=None,
				)

		except Exception as e:
			return DetachEntityResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		return DetachEntityResponseType(
			status_code=200,
			status_message="Success",
			data=AttachedEntityType(**row),
		)
