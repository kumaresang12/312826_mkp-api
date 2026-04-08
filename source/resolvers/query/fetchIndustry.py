from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchIndustrySchema import IndustryOutputSchema, IndustryModel

async def fetch_industry(root,info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
        query = """
            SELECT
                industry_id,
                industry_name,
                description,
                is_active,
                image,
                industry_category_id
            FROM neump.industry
            WHERE is_active = TRUE
            ORDER BY industry_id;
        """
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            industries = [IndustryModel(
                industry_id=r["industry_id"],
                industry_name=r["industry_name"],
                description=r["description"],
                is_active=r["is_active"],
                image=r["image"],
                industry_category_id=r["industry_category_id"],
            )
            for r in records
        ]
        return IndustryOutputSchema(
            status_code=200,
            status_message="Success",
            data=industries
        )
    except Exception as e:
        print(f"ERROR while Fetching Industry Data: {str(e)}") 
        return IndustryOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''query FetchIndustry {
    fetchIndustry {
        statusCode
        statusMessage
        data {
            industryId
            industryName
            description
            isActive
            image
            industryCategoryId
        }
    }
}'''