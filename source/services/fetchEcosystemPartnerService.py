from typing import List, Dict, Any

async def fetchEcosystemPartnerService(db_pool) -> List[Dict[str, Any]]:
    try:
        async with db_pool.acquire() as connection:
            query = """
                SELECT
                    ecosystem_partner_id,
                    ecosystem_partner_name,
                    description,
                    is_active,
                    image
                FROM neump.ecosystem_partner
                WHERE is_active = TRUE
                ORDER BY ecosystem_partner_id
            """
            records = await connection.fetch(query)
            return [dict(r) for r in records]

    except Exception as e:
        print(f"error in ecosystempartnerservice: {str(e)}") 
        raise Exception(str(e))