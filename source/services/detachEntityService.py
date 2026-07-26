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


async def get_attachment_detached_state(pool: Pool, tenant_id: int, attachment_id: int):
	"""Return detached_at (may be None) for the attachment, or the sentinel
	string 'NOT_FOUND' if no row matches the (tenant_id, id) pair.
	Used to distinguish ATTACHMENT_NOT_FOUND vs ENTITY_ALREADY_DETACHED.
	"""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT detached_at
			FROM hierarchy_app.attached_entity
			WHERE tenant_id = $1 AND id = $2
			""",
			tenant_id,
			attachment_id,
		)
		if row is None:
			return "NOT_FOUND"
		return row["detached_at"]


async def detach_entity(pool: Pool, tenant_id: int, attachment_id: int, detached_by):
	"""Soft-detach an active attachment.

	Sets detached_at = CURRENT_TIMESTAMP and, when supplied, detached_by.
	Only rows with detached_at IS NULL are affected.
	Returns the updated row as a dict, or None when no active attachment matched
	(caller must then decide ATTACHMENT_NOT_FOUND vs ENTITY_ALREADY_DETACHED).
	"""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			UPDATE hierarchy_app.attached_entity
			SET detached_at = CURRENT_TIMESTAMP,
				detached_by = COALESCE($3, detached_by)
			WHERE tenant_id = $1
			  AND id = $2
			  AND detached_at IS NULL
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
			tenant_id,
			attachment_id,
			detached_by,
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
