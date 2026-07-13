from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchEcosystemPartnerSchema import EcosystemOutputSchema, EcosystemPartnerModel

async def fetch_ecosystem_partner(root,info):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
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
        async with db_pool.acquire() as connection:
            records = await connection.fetch(query)
            ecosystem_partner = [EcosystemPartnerModel(
                ecosystem_partner_id=r["ecosystem_partner_id"],
                ecosystem_partner_name=r["ecosystem_partner_name"],
                description=r["description"],
                is_active=r["is_active"],
                image=r["image"],
            )
            for r in records
        ]
        return EcosystemOutputSchema(
            status_code=200,
            status_message="Success",
            data=ecosystem_partner
        )
    except Exception as e:
        print(f"ERROR while Fetching Ecosystem Partner Data: {str(e)}") 
        return EcosystemOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )

'''query FetchEcosystemPartner {
    fetchEcosystemPartner {
        statusCode
        statusMessage
        data {
            ecosystemPartnerId
            ecosystemPartnerName
            description
            isActive
            image
        }
    }
}'''