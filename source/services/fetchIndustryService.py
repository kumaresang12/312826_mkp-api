from typing import List, Dict, Any
from schemas.fetchIndustrySchema import IndustryInputSchema

async def fetchIndustryService(industryinput: IndustryInputSchema, db_pool) -> List[Dict[str, Any]]:
    try:
        async with db_pool.acquire() as connection:
            query = """
                SELECT
                    industry_id,
                    industry_name,
                    description,
                    is_active,
                    image,
                    industry_category_id
                FROM neump.industry
                WHERE industry_id = ANY($1)
                AND is_active = TRUE
                ORDER BY industry_id;
            """
            records = await connection.fetch(query, industryinput.industry_id)
            return [dict(r) for r in records]

    except Exception as e:
        print(f"error in industryservice: {str(e)}") 
        raise Exception(str(e))