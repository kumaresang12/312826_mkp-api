from connector.database.postgresConnector import get_db_pool, DBConnectionError

async def fetch_agent_validation_status(root, info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        
        contribution_id = root.contribution_id

        query = """
            SELECT validator_name FROM neump.contribution_validation
            WHERE contribution_id = $1
        """

        async with db_pool.acquire() as connection:
            rows = await connection.fetch(query, contribution_id)
        
        if not rows:
            return {
                "validationStages": []
            }
        return {
            "validationStages": [row["validator_name"] for row in rows]
        }
        
    except Exception as e:
        print(f"Error is {e}")
        return {
            "validationStages": []
        }
