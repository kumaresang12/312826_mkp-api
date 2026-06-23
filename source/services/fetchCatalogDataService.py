from asyncpg import Pool
import logging
from resolvers.query.fetchAgentsQuery import fetch_agents_query
from resolvers.query.fetchMCPsQuery import fetch_mcps_query
from resolvers.query.fetchSkillsQuery import fetch_skills_query

logger = logging.getLogger(__name__)


async def fetch_catalog_data(pool: Pool, info=None):

    async with pool.acquire() as conn:

        try:
            rows = await conn.fetch("""
                SELECT
                    c.catalog_id,
                    c.catalog_name,
                    c.catalog_description,
                    c.is_active AS catalog_active,
                    cd.catalog_data_id,
                    cd.catalog_data_name,
                    cd.is_active AS data_active,
                    cd.icon
                FROM neump.catalog c
                LEFT JOIN neump.catalog_data cd
                ON c.catalog_id = cd.catalog_id
                ORDER BY c.catalog_id, cd.display_order
            """)

            catalogs = {}
            catalog_to_data_mapping = {}

            for row in rows:

                cid = row["catalog_id"]
                cd_id = row["catalog_data_id"]

                if cid not in catalogs:
                    catalogs[cid] = {
                        "catalog_id": cid,
                        "catalog_name": row["catalog_name"],
                        "catalog_description": row["catalog_description"],
                        "is_active": row["catalog_active"],
                        "catalog_items": []
                    }
                    catalog_to_data_mapping[cid] = []

                if cd_id:
                    catalogs[cid]["catalog_items"].append({
                        "catalog_data_id": cd_id,
                        "catalog_data_name": row["catalog_data_name"],
                        "is_active": row["data_active"],
                        "icon": row["icon"]
                    })
                    catalog_to_data_mapping[cid].append(cd_id)
            print(catalog_to_data_mapping)

            # Get counts by calling fetch query functions for each catalog
            catalog_counts = {}
            catalog_data_counts = {}
            
            # Fetch counts for each catalog_id
            print(f"Fetching counts for {len(catalog_to_data_mapping)} catalogs...")
            for cid in catalog_to_data_mapping.keys():
                print(f"Processing catalog_id: {cid}")
                # Fetch agents count for this catalog_id
                agents_result = await fetch_agents_query(None, info, catalog_id=cid, limit=1, page=1)
                agent_count = len(agents_result.data) if agents_result and hasattr(agents_result, 'data') and agents_result.data else 0
                print(f"  Catalog {cid} - Agents: {agent_count}")
                
                # Fetch mcps count for this catalog_id
                mcps_result = await fetch_mcps_query(None, info, catalog_id=cid, limit=1, page=1)
                mcp_count = len(mcps_result.data) if mcps_result and hasattr(mcps_result, 'data') and mcps_result.data else 0
                print(f"  Catalog {cid} - MCPs: {mcp_count}")
                
                # Fetch skills count for this catalog_id
                skills_result = await fetch_skills_query(None, info, catalog_id=cid, limit=1, page=1)
                skill_count = len(skills_result.data) if skills_result and hasattr(skills_result, 'data') and skills_result.data else 0
                print(f"  Catalog {cid} - Skills: {skill_count}")
                
                catalog_counts[cid] = {
                    "agent_count": agent_count,
                    "mcp_count": mcp_count,
                    "skill_count": skill_count
                }
            
            print(f"\nCatalog counts: {catalog_counts}")
            
            # Fetch counts for each catalog_data_id
            print(f"\nFetching counts for catalog_data items...")
            for cid, cd_ids in catalog_to_data_mapping.items():
                for cd_id in cd_ids:
                    print(f"Processing catalog_data_id: {cd_id} (catalog_id: {cid})")
                    # Fetch agents count for this catalog_data_id
                    agents_result = await fetch_agents_query(None, info, catalog_id=cid, catalog_data_id=cd_id, limit=1, page=1)
                    agent_count = len(agents_result.data) if agents_result and hasattr(agents_result, 'data') and agents_result.data else 0
                    print(f"  CatalogData {cd_id} - Agents: {agent_count}")
                    
                    # Fetch mcps count for this catalog_data_id
                    mcps_result = await fetch_mcps_query(None, info, catalog_id=cid, catalog_data_id=cd_id, limit=1, page=1)
                    mcp_count = len(mcps_result.data) if mcps_result and hasattr(mcps_result, 'data') and mcps_result.data else 0
                    print(f"  CatalogData {cd_id} - MCPs: {mcp_count}")
                    
                    # Fetch skills count for this catalog_data_id
                    skills_result = await fetch_skills_query(None, info, catalog_id=cid, catalog_data_id=cd_id, limit=1, page=1)
                    skill_count = len(skills_result.data) if skills_result and hasattr(skills_result, 'data') and skills_result.data else 0
                    print(f"  CatalogData {cd_id} - Skills: {skill_count}")
                    
                    catalog_data_counts[cd_id] = {
                        "agent_count": agent_count,
                        "mcp_count": mcp_count,
                        "skill_count": skill_count
                    }

            print(f"\nCatalog data counts: {catalog_data_counts}")

            # Add counts to catalog and catalog_items
            print(f"\nAdding counts to catalogs...")
            for cid, catalog in catalogs.items():
                counts = catalog_counts.get(cid, {"agent_count": 0, "mcp_count": 0, "skill_count": 0})
                catalog["total_count"] = counts["agent_count"] + counts["mcp_count"] + counts["skill_count"]
                print(f"Catalog {cid} total_count: {catalog['total_count']}")
                
                for item in catalog["catalog_items"]:
                    cd_id = item["catalog_data_id"]
                    item_counts = catalog_data_counts.get(cd_id, {"agent_count": 0, "mcp_count": 0, "skill_count": 0})
                    item["total_count"] = item_counts["agent_count"] + item_counts["mcp_count"] + item_counts["skill_count"]
                    print(f"  CatalogData {cd_id} total_count: {item['total_count']}")

            print(f"\nReturning {len(catalogs)} catalogs")
            return catalogs.values()

        except Exception as e:
            logger.error(f"Error fetching catalog data: {str(e)}")
            return None

