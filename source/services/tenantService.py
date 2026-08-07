from asyncpg import Pool


async def create_tenant(pool: Pool, data: dict):
	"""Insert a new tenant row and return the created record as a dict.

	Raises asyncpg.exceptions.UniqueViolationError when `code` already exists.
	"""
	async with pool.acquire() as conn:
		row = await conn.fetchrow(
			"""
			INSERT INTO hierarchy_app.tenant
				(code, name, description, max_depth, created_by, updated_by)
			VALUES ($1, $2, $3, $4, $5, $5)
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
			""",
			data["code"],
			data["name"],
			data.get("description"),
			data.get("max_depth", 9),
			data.get("created_by"),
		)
		return dict(row) if row else None

