from asyncpg import Pool


_TENANT_RETURNING = """
	RETURNING id,
			  code,
			  name,
			  description,
			  max_depth,
			  status,
			  created_by,
			  updated_by,
			  created_at,
			  updated_at
"""


async def get_tenant_by_code(pool: Pool, code: str):
	"""Return tenant row (any status) for the given code, or None."""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			SELECT id, code, name, description, max_depth, status,
				   created_by, updated_by, created_at, updated_at
			FROM hierarchy_app.tenant
			WHERE code = $1
			""",
			code,
		)
		return dict(row) if row else None


async def update_tenant_by_code(pool: Pool, code: str, data: dict):
	"""Partial update of a tenant identified by code.

	Only keys present in `data` are applied. `updated_at` is always refreshed.
	Returns the updated row as a dict, or None if no tenant matched.
	"""
	set_clauses = []
	values = []
	idx = 1

	for column in ("name", "description", "max_depth", "updated_by"):
		if column in data:
			set_clauses.append(f"{column} = ${idx}")
			values.append(data[column])
			idx += 1

	# Always bump updated_at
	set_clauses.append("updated_at = CURRENT_TIMESTAMP")

	if len(set_clauses) == 1:
		# Only the timestamp bump would happen -> nothing meaningful to update
		return await get_tenant_by_code(pool, code)

	values.append(code)
	query = f"""
		UPDATE hierarchy_app.tenant
		SET {', '.join(set_clauses)}
		WHERE code = ${idx}
		{_TENANT_RETURNING}
	"""

	async with pool.acquire() as conn:
		row = await conn.fetchrow(query, *values)
		return dict(row) if row else None
