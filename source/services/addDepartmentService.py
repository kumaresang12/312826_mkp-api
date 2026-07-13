from asyncpg import Pool
import logging

logger = logging.getLogger(__name__)


async def create_department(pool: Pool, department_name: str):
    """
    Creates a department only if it does not already exist.
    This avoids duplicates without requiring a DB constraint.
    """

    async with pool.acquire() as conn:
        try:
            #Checking if department already exists
            existing = await conn.fetchrow("""
                SELECT 1
                FROM neump.department
                WHERE department_name = $1
            """, department_name)

            if existing:
                logger.info(f"Department already exists: {department_name}")
                return "exists"

            #Inserting new department
            await conn.execute("""
                INSERT INTO neump.department (department_name, description)
                VALUES ($1, 'NA')
            """, department_name)

            return "created"

        except Exception as e:
            logger.error(f"Error creating department: {str(e)}")
            return "error"
