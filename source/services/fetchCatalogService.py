from typing import List, Dict, Any
import json
from pathlib import Path
from services.fetchIndustryService import fetchIndustryService
from schemas.fetchCatalogSchema import IndustryInputSchema

async def fetchCatalogService(data: dict, db_pool) -> List[Dict[str, Any]]:
    try:
        async with db_pool.acquire() as connection:
            BASE_DIR = Path(__file__).resolve().parent.parent
            catalog_path = BASE_DIR / "config" / "catalog.json"
            with open(catalog_path, "r", encoding="utf-8") as f:
                catalog_config = json.load(f)
            catalog_response={}
            for solution in data:
                solution_id = solution["solution_id"]
                table_name = solution["reference_table_name"]
                if solution_id not in catalog_response:
                    catalog_response[solution_id] = {
                        "solution_id":solution_id,
                        "solution_name": solution["solution_name"],
                        "industry_details": {}
                    }
                industry_input = IndustryInputSchema(
                    industry_id=solution['industry_id']
                )
                industry_data = await fetchIndustryService(industry_input, db_pool)
                for industry in industry_data:
                    industry_id = industry.get('industry_id')
                    industries = catalog_response[solution_id]["industry_details"]
                    if industry_id not in industries:
                        industries[industry_id] = {
                            "industry_id": industry_id,
                            "industry_name": industry.get('industry_name'),
                            "asset_details": []
                        }
                    if table_name == "agent":
                        query = f"""
                            SELECT asset_id, name, description, industry_type_id, image, price, agent_protocol, provider
                            FROM neump.{table_name} WHERE is_active = TRUE AND is_publish = TRUE AND industry_type_id = {industry_id}
                        """
                        rows = await connection.fetch(query)
                        records = [dict(r) for r in rows]
                    else:
                        records = [item for item in catalog_config.get(table_name, []) if item.get("industry_type_id") == industry_id]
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
            return final_response

    except Exception as e:
        print(f"error in Catalogservice: {str(e)}")
        raise Exception(str(e))
    
