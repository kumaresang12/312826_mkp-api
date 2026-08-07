import json
from asyncpg import Pool


_NODE_RETURNING = """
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
"""


async def get_active_tenant_by_code(pool: Pool, code: str):
	"""Return active tenant row (id) for the given code, or None."""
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


async def update_active_node(pool: Pool, tenant_id: int, node_id: int, data: dict):
	"""Partial update of an active hierarchy node scoped by tenant.

	Only keys present in `data` are applied. `updated_at` is always refreshed.
	Returns the updated row as a dict, or None if no active node matched.

	Depth and parent are NEVER updatable via this function per the design.
	"""
	# Whitelisted columns only — depth / parent_id / tenant_id / status / archived_at excluded
	set_clauses = []
	values = []
	idx = 1

	for column in ("name", "slug", "description", "icon", "sort_order", "updated_by"):
		if column in data:
			set_clauses.append(f"{column} = ${idx}")
			values.append(data[column])
			idx += 1

	if "metadata" in data:
		metadata = data["metadata"]
		if metadata is not None:
			metadata = json.dumps(metadata)
		set_clauses.append(f"metadata = ${idx}::jsonb")
		values.append(metadata)
		idx += 1

	# Always bump updated_at
	set_clauses.append("updated_at = CURRENT_TIMESTAMP")

	if len(set_clauses) == 1:
		# Nothing meaningful to change; just return current active row
		async with pool.acquire() as conn:
			row = await conn.fetchrow(
				"""
				SELECT id, tenant_id, parent_id, name, slug, description,
					   depth, sort_order, status, metadata,
					   created_by, updated_by, created_at, updated_at, archived_at
				FROM hierarchy_app.hierarchy_node
				WHERE tenant_id = $1 AND id = $2 AND status = 'active'
				""",
				tenant_id,
				node_id,
			)
			return _deserialize(dict(row)) if row else None

	# Bind tenant_id and node_id after the SET values
	values.append(tenant_id)
	tenant_idx = idx
	idx += 1
	values.append(node_id)
	node_idx = idx

	query = f"""
		UPDATE hierarchy_app.hierarchy_node
		SET {', '.join(set_clauses)}
		WHERE tenant_id = ${tenant_idx}
		  AND id = ${node_idx}
		  AND status = 'active'
		{_NODE_RETURNING}
	"""

	async with pool.acquire() as conn:
		row = await conn.fetchrow(query, *values)
		return _deserialize(dict(row)) if row else None


def _deserialize(row: dict) -> dict:
	"""Decode JSONB metadata back into a Python object when possible."""
	if row and row.get("metadata") is not None and isinstance(row["metadata"], str):
		try:
			row["metadata"] = json.loads(row["metadata"])
		except (ValueError, TypeError):
			pass
	return row
