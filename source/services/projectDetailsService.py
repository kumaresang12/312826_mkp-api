from asyncpg import Pool
from schemas.projectDetails import ProjectDetailsGet, ProjectDetailsCreate


async def get_all_projects(pool: Pool):
    async with pool.acquire() as connection:
        query = """
            SELECT
                project_id,
                project_name,
                project_description,
                project_owner,
                created_on,
                updated_on,
                created_by,
                updated_by,
                is_active,
                budget_allocated
            FROM neump.project_details
            WHERE is_active = TRUE
            ORDER BY project_id
        """
        rows = await connection.fetch(query)
        return [
            ProjectDetailsGet(
                project_id=r["project_id"],
                project_name=r["project_name"],
                project_description=r["project_description"],
                project_owner=r["project_owner"],
                created_on=r["created_on"],
                updated_on=r["updated_on"],
                created_by=r["created_by"],
                updated_by=r["updated_by"],
                is_active=r["is_active"],
                budget_allocated=r["budget_allocated"],
            )
            for r in rows
        ]


async def create_project(pool: Pool, project: ProjectDetailsCreate):
    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
                INSERT INTO neump.project_details
                (
                    project_name,
                    project_description,
                    project_owner,
                    created_on,
                    updated_on,
                    created_by,
                    updated_by,
                    is_active,
                    budget_allocated
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
                RETURNING project_id
            """
            return await connection.fetchval(
                query,
                project.project_name,
                project.project_description,
                project.project_owner,
                project.created_on,
                project.updated_on,
                project.created_by,
                project.updated_by,
                project.is_active,
                project.budget_allocated,
            )


async def get_project_by_id(pool: Pool, project_id: int):
    async with pool.acquire() as connection:
        query = """
            SELECT
                project_id,
                project_name,
                project_description,
                project_owner,
                created_on,
                updated_on,
                created_by,
                updated_by,
                is_active,
                budget_allocated
            FROM neump.project_details
            WHERE project_id = $1
              AND is_active = TRUE
        """
        row = await connection.fetchrow(query, project_id)
        return (
            ProjectDetailsGet(
                project_id=row["project_id"],
                project_name=row["project_name"],
                project_description=row["project_description"],
                project_owner=row["project_owner"],
                created_on=row["created_on"],
                updated_on=row["updated_on"],
                created_by=row["created_by"],
                updated_by=row["updated_by"],
                is_active=row["is_active"],
                budget_allocated=row["budget_allocated"],
            )
            if row
            else None
        )


async def update_project(
    pool: Pool,
    project_id: int,
    project: ProjectDetailsCreate,
):
    async with pool.acquire() as connection:
        async with connection.transaction():
            query = """
                UPDATE neump.project_details
                SET
                    project_name = $1,
                    project_description = $2,
                    project_owner = $3,
                    created_on = $4,
                    updated_on = $5,
                    created_by = $6,
                    updated_by = $7,
                    is_active = $8,
                    budget_allocated = $9
                WHERE project_id = $10
            """
            return await connection.execute(
                query,
                project.project_name,
                project.project_description,
                project.project_owner,
                project.created_on,
                project.updated_on,
                project.created_by,
                project.updated_by,
                project.is_active,
                project.budget_allocated,
                project_id,
            )


async def delete_project(pool: Pool, project_id: int):
    async with pool.acquire() as connection:
        query = """
            DELETE FROM neump.project_details
            WHERE project_id = $1
        """
        return await connection.execute(query, project_id)
