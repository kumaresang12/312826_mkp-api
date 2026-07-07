from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def get_projects_by_enterprise_id(pool: Pool, enterprise_id: str):
    async with pool.acquire() as conn:
        try:
            # One row per user — project_ids is an array e.g. {1, 2, 3}
            rows = await conn.fetch("""
                SELECT
                    pd.project_id,
                    pd.project_name,
                    pd.project_description,
                    pd.project_owner,
                    pd.created_on,
                    pd.updated_on,
                    pd.created_by,
                    pd.updated_by,
                    pd.is_active,
                    pd.budget_allocated
                FROM neump.project_details pd
                JOIN neump.user_project_membership upm
                    ON pd.project_id = ANY(upm.project_ids)
                WHERE upm.enterprise_id = $1
                  AND upm.is_active = TRUE
                  AND pd.is_active = TRUE
                ORDER BY pd.project_id
            """, enterprise_id)

            if rows:
                return [dict(row) for row in rows]

            # Fallback: no membership record found — return all active projects
            rows = await conn.fetch("""
                SELECT
                    project_id, project_name, project_description,
                    project_owner, created_on, updated_on,
                    created_by, updated_by, is_active, budget_allocated
                FROM neump.project_details
                WHERE is_active = TRUE
                ORDER BY project_id
            """)
            return [dict(row) for row in rows]

        except Exception as e:
            logger.error(f"Error fetching projects for enterprise_id={enterprise_id}: {e}")
            try:
                rows = await conn.fetch("""
                    SELECT
                        project_id, project_name, project_description,
                        project_owner, created_on, updated_on,
                        created_by, updated_by, is_active, budget_allocated
                    FROM neump.project_details
                    WHERE is_active = TRUE
                    ORDER BY project_id
                """)
                return [dict(row) for row in rows]
            except Exception as fallback_err:
                logger.error(f"Fallback project fetch also failed: {fallback_err}")
                return []
