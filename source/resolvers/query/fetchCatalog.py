from pathlib import Path
import json
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from resolvers.query.fetchIndustry import fetch_industry
from schemas.graphql.fetchCatalogSchema import CatalogOutputSchema
from resolvers.query.fetchSolution import fetch_solutions
async def fetch_catalog(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        federated_tenant_id = kwargs.get("federated_tenant_id")
        try:
            federated_tenant_id = int(federated_tenant_id) if federated_tenant_id is not None else None
        except (TypeError, ValueError):
            federated_tenant_id = None

        async with db_pool.acquire() as connection:

            # Load catalog.json
            BASE_DIR = Path(__file__).resolve().parent.parent.parent
            catalog_path = BASE_DIR / "config" / "catalog.json"
            with open(catalog_path, "r", encoding="utf-8") as f:
                catalog_config = json.load(f)
            # Fetch solutions
            solutions = await fetch_solutions(root, info)
            if solutions.status_code != 200:
                raise Exception("Failed to fetch solutions")
            catalog_response = {}
            for solution in solutions.data:
                solution_id = solution.solution_id
                table_name = solution.reference_table_name
                if solution_id not in catalog_response:
                    catalog_response[solution_id] = {
                        "solution_id": solution_id,
                        "solution_name": solution.solution_name,
                        "industry_details": {}
                    }
                industry_data = await fetch_industry(root, info)

                for industry in industry_data.data:
                    industry_id = industry.industry_id
                    industries = catalog_response[solution_id]["industry_details"]
                    if industry_id not in industries:
                        industries[industry_id] = {
                            "industry_id": industry_id,
                            "industry_name": industry.industry_name,
                            "asset_details": []
                        }

                    # Fetch assets
                    if table_name == "agent":
                        if federated_tenant_id is not None:
                            asset_query = f"""
                                SELECT asset_id, name, description, industry_type_id, image, price, agent_protocol, provider
                                FROM neump.{table_name}
                                WHERE is_active = TRUE AND is_publish = TRUE AND industry_type_id = {industry_id}
                                AND federated_tenant_id = $1
                            """
                            rows = await connection.fetch(asset_query, federated_tenant_id)
                        else:
                            asset_query = f"""
                                SELECT asset_id, name, description, industry_type_id, image, price, agent_protocol, provider
                                FROM neump.{table_name}
                                WHERE is_active = TRUE AND is_publish = TRUE AND industry_type_id = {industry_id}
                                AND federated_tenant_id IS NULL
                            """
                            rows = await connection.fetch(asset_query)
                        records = [dict(r) for r in rows]
                    else:
                        records = [
                            item for item in catalog_config.get(table_name, [])
                            if item.get("industry_type_id") == industry_id
                        ]

                    for asset in records:
                        industries[industry_id]["asset_details"].append({
                            "assets_id": asset.get("asset_id"),
                            "asset_name": asset.get("name"),
                            "description": asset.get("description"),
                            "price": asset.get("price"),
                            "image": asset.get("image"),
                            "agent_protocol": asset.get("agent_protocol"),
                            "provider": asset.get("provider")
                        })

            final_response = []
            for solution in catalog_response.values():
                solution["industry_details"] = list(solution["industry_details"].values())
                final_response.append(solution)

            return CatalogOutputSchema(
                status_code=200,
                status_message="Success",
                data=final_response
            )

    except Exception as e:
        print(f"ERROR in fetch_catalog: {str(e)}")
        return CatalogOutputSchema(
            status_code=500,
            status_message="Failed",
            data=[]
        )


'''query FetchCatalog {
  fetchcatalog {
    status_code
    status_message
    data 
  }
}'''