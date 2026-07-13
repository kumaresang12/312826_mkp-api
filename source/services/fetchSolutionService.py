from typing import List, Dict, Any

async def fetchSolutionService(db_pool) -> List[Dict[str, Any]]:
    try:
        async with db_pool.acquire() as connection:
            query = """
                SELECT 
                    solution_id,
                    solution_name,
                    description,
                    is_active,
                    image,
                    industry_id,
                    reference_table_name
                FROM neump.solution
                WHERE is_active = TRUE
                ORDER BY solution_id
            """
            records = await connection.fetch(query)
            return [dict(r) for r in records]

    except Exception as e:
        print(f"error in solutionservice: {str(e)}") 
        raise Exception(str(e))