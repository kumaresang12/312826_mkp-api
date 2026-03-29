import os
from dotenv import load_dotenv

if os.path.exists(".env"):
    load_dotenv()


async def package_update_deploy_status(db_pool, agent_id: int) -> tuple:
    """
    Update deployed status to TRUE and return details
    """
    try:
        async with db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                UPDATE neump.agent
                SET deployed = TRUE,
                    is_publish = TRUE,
                    updated_at = now()
                WHERE agent_id = $1
                RETURNING agent_id, contribution_id, deployed, updated_at
                """,
                agent_id
            )

            if not row:
                return False, None

            return True, {
                "agent_id": row["agent_id"],
                "contribution_id": str(row["contribution_id"]),
                "deployed": row["deployed"],
                "updated_at": str(row["updated_at"])
            }

    except Exception as e:
        print(f"Service Error (deploy status update): {str(e)}")
        raise e
