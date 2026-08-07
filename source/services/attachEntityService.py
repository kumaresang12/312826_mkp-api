import json
from asyncpg import Pool


async def get_active_tenant_by_code(pool: Pool, code: str):
	"""Return active tenant row (id) for the given code, or None."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT id, status
			FROM hierarchy_app.tenant
			WHERE code = $1 AND status = 'active'
			""",
			code,
		)
		return dict(row) if row else None


async def get_active_tenant_by_id(pool: Pool, tenant_id: int):
	"""Return active tenant row (id, code) for the given id, or None."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT id, code, status
			FROM hierarchy_app.tenant
			WHERE id = $1 AND status = 'active'
			""",
			tenant_id,
		)
		return dict(row) if row else None


async def get_node_status(pool: Pool, tenant_id: int, node_id: int):
	"""Return node status ('active'/'archived') scoped by tenant, or None if not found."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT status
			FROM hierarchy_app.hierarchy_node
			WHERE tenant_id = $1 AND id = $2
			""",
			tenant_id,
			node_id,
		)
		return row["status"] if row else None


async def attach_entity(pool: Pool, data: dict):
	"""Insert an attached_entity row and return the created record as a dict.

	Raises asyncpg.exceptions.UniqueViolationError when the same active
	(tenant_id, node_id, owner_service, entity_type, entity_id) already exists
	(enforced by uq_active_attachment partial index).
	"""
	relation_metadata = data.get("relation_metadata")
	if relation_metadata is not None:
		relation_metadata = json.dumps(relation_metadata)

	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			INSERT INTO hierarchy_app.attached_entity
				(tenant_id, node_id, owner_service, entity_type, entity_id,
				 relation_metadata, attached_by)
			VALUES ($1, $2, $3, $4, $5, $6::jsonb, $7)
			RETURNING id,
					  tenant_id,
					  node_id,
					  owner_service,
					  entity_type,
					  entity_id,
					  relation_metadata,
					  attached_by,
					  attached_at,
					  detached_by,
					  detached_at
			""",
			data["tenant_id"],
			data["node_id"],
			data.get("owner_service"),
			data["entity_type"],
			data["entity_id"],
			relation_metadata,
			data.get("attached_by"),
		)
		result = dict(row) if row else None
		if (
			result
			and result.get("relation_metadata") is not None
			and isinstance(result["relation_metadata"], str)
		):
			try:
				result["relation_metadata"] = json.loads(result["relation_metadata"])
			except (ValueError, TypeError):
				pass
		return result
