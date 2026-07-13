import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()


async def package_update_approve_status( db_pool, agent_id: int, branch: str ) -> tuple[bool, str | None]:
    """
    Approve agent and return (success, contribution_id)
    """
    async with db_pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            UPDATE neump.agent
            SET validation_status = 'approved',
                is_publish = FALSE,
                branch = $1,
                merge_ref = '',
                updated_at = now()
            WHERE agent_id = $2
            RETURNING contribution_id
            """,
            branch,
            agent_id
        )

        if not row:
            return False, None

        return True, str(row["contribution_id"])
