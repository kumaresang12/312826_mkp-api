import graphene
import asyncpg

from connector.database.postgresConnector import get_db_pool, DBConnectionError
import services.attachEntityService as service
from schemas.graphql.attachEntityInputSchema import AttachEntityInput
from schemas.graphql.attachedEntityTypeSchema import (
	AttachEntityResponseType,
	AttachedEntityType,
)


class AttachEntityMutation(graphene.Mutation):
	class Arguments:
		tenant_code = graphene.String(required=True)
		node_id = graphene.ID(required=True)
		input = AttachEntityInput(required=True)

	Output = AttachEntityResponseType

	async def mutate(self, info, tenant_code, node_id, input):
		# Validate identifiers
		tenant_code = (tenant_code or "").strip()
		if not tenant_code:
			return AttachEntityResponseType(
				status_code=400,
				status_message="Failed: tenantCode is required",
				data=None,
			)

		try:
			node_id_int = int(node_id)
		except (TypeError, ValueError):
			return AttachEntityResponseType(
				status_code=400,
				status_message="Failed: nodeId must be a numeric id",
				data=None,
			)

		entity_type = (input.get("entity_type") or "").strip()
		entity_id = (input.get("entity_id") or "").strip()
		if not entity_type or not entity_id:
			return AttachEntityResponseType(
				status_code=400,
				status_message="Failed: entityType and entityId are required",
				data=None,
			)

		pool = await get_db_pool()
		if isinstance(pool, DBConnectionError):
			return AttachEntityResponseType(
				status_code=500,
				status_message=f"Failed: {pool.error}",
				data=None,
			)

		try:
			# 1. Resolve active tenant by code
			tenant = await service.get_active_tenant_by_code(pool, tenant_code)
			if not tenant:
				return AttachEntityResponseType(
					status_code=404,
					status_message="Failed: TENANT_NOT_FOUND",
					data=None,
				)

			# 2. Resolve node scoped by tenant; distinguish not-found vs archived
			node_status = await service.get_node_status(pool, tenant["id"], node_id_int)
			if node_status is None:
				return AttachEntityResponseType(
					status_code=404,
					status_message="Failed: NODE_NOT_FOUND",
					data=None,
				)
			if node_status != "active":
				return AttachEntityResponseType(
					status_code=400,
					status_message="Failed: NODE_NOT_ACTIVE",
					data=None,
				)

			payload = {
				"tenant_id": tenant["id"],
				"node_id": node_id_int,
				"owner_service": input.get("owner_service"),
				"entity_type": entity_type,
				"entity_id": entity_id,
				"relation_metadata": input.get("relation_metadata"),
				"attached_by": input.get("attached_by"),
			}

			row = await service.attach_entity(pool, payload)

		except asyncpg.exceptions.UniqueViolationError:
			return AttachEntityResponseType(
				status_code=409,
				status_message="Failed: ENTITY_ALREADY_ATTACHED",
				data=None,
			)
		except asyncpg.exceptions.ForeignKeyViolationError as e:
			return AttachEntityResponseType(
				status_code=400,
				status_message=f"Failed: foreign key violation ({e.constraint_name})",
				data=None,
			)
		except Exception as e:
			return AttachEntityResponseType(
				status_code=500,
				status_message=f"Failed: {str(e)}",
				data=None,
			)

		return AttachEntityResponseType(
			status_code=200,
			status_message="Success",
			data=AttachedEntityType(**row) if row else None,
		)
