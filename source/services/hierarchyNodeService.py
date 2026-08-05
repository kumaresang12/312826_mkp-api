import json
from asyncpg import Pool


async def get_active_tenant_by_code(pool: Pool, code: str):
	"""Return active tenant row (id, max_depth) for the given code, or None."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT id, max_depth, status
			FROM hierarchy_app.tenant
			WHERE code = $1 AND status = 'active'
			""",
			code,
		)
		return dict(row) if row else None


async def get_active_node(pool: Pool, tenant_id: int, node_id: int):
	"""Return active node row within the given tenant, or None."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT id, tenant_id, parent_id, depth, status
			FROM hierarchy_app.hierarchy_node
			WHERE tenant_id = $1 AND id = $2 AND status = 'active'
			""",
			tenant_id,
			node_id,
		)
		return dict(row) if row else None


async def create_hierarchy_node(pool: Pool, data: dict):
	"""Insert a hierarchy node and return the created record as a dict."""
	metadata = data.get("metadata")
	if metadata is not None:
		metadata = json.dumps(metadata)

	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			INSERT INTO hierarchy_app.hierarchy_node
				(tenant_id, parent_id, name, slug, description, icon, depth,
				 sort_order, metadata, created_by, updated_by)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9::jsonb, $10, $10)
			RETURNING id,
					  tenant_id,
					  parent_id,
					  name,
					  slug,
					  description,
                      icon,
					  depth,
					  sort_order,
					  status,
					  metadata,
					  created_by,
					  updated_by,
					  created_at,
					  updated_at,
					  archived_at
			""",
			data["tenant_id"],
			data.get("parent_id"),
			data["name"],
			data["slug"],
			data.get("description"),
			data["depth"],
			data.get("sort_order", 0),
			metadata,
			data.get("created_by"),
		)
		result = dict(row) if row else None
		if result and result.get("metadata") is not None and isinstance(result["metadata"], str):
			try:
				result["metadata"] = json.loads(result["metadata"])
			except (ValueError, TypeError):
				pass
		return result
