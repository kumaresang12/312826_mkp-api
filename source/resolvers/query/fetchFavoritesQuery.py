from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.fetchFavoritesSchema import FetchUserAssetsOutput, UserAssetsModel
from resolvers.query.fetchAgentsQuery import fetch_agents_query
from resolvers.query.fetchMCPsQuery import fetch_mcps_query
from services.auth.check_kcrole_settings import check_roles_data_none
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER
from resolvers.query.fetchSkillsQuery import fetch_skills_query
from resolvers.query.fetchDataProductsQuery import fetch_data_products_query
from resolvers.query.fetchPluginsQuery import fetch_plugins_query
 
def separate_asset_ids(asset_ids):
    """Separate asset IDs into agent IDs and MCP IDs based on prefix."""
    agent_ids = []
    mcp_ids = []
    skill_ids = []
    dataproduct_ids = []
    plugin_ids = []
    for asset_id in asset_ids:
        if asset_id.startswith("agent_"):
            agent_ids.append(asset_id)
        elif asset_id.startswith("mcp_"):
            mcp_ids.append(asset_id)
        elif asset_id.startswith("skill_"):
            skill_ids.append(asset_id)
        elif asset_id.startswith("dataproduct_"):
            dataproduct_ids.append(asset_id)
        elif asset_id.startswith("plugin_"):
            plugin_ids.append(asset_id)

    return agent_ids, mcp_ids, skill_ids, dataproduct_ids, plugin_ids
 
 
async def fetch_assets_by_type(root, info, asset_ids, lang):
    """Fetch assets by separating agent and MCP IDs and calling respective queries."""
    if not asset_ids:
        return []
 
    agent_ids, mcp_ids, skill_ids, dataproduct_ids, plugin_ids = separate_asset_ids(asset_ids)
    combined_assets = []
 
    # Fetch agents if any agent IDs exist
    if agent_ids:
        agents_response = await fetch_agents_query(root, info, asset_ids=agent_ids, lang=lang)
        if agents_response.data:
            combined_assets.extend(agents_response.data)
 
    # Fetch MCPs if any MCP IDs exist
    if mcp_ids:
        mcps_response = await fetch_mcps_query(root, info, asset_ids=mcp_ids, lang=lang)
        if mcps_response.data:
            combined_assets.extend(mcps_response.data)
    
    # Fetch Skills if any Skill IDs exist
    if skill_ids:
        skills_response = await fetch_skills_query(root, info, asset_ids=skill_ids, lang=lang)
        if skills_response.data:
            combined_assets.extend(skills_response.data)
    
    # Fetch Data Products if any Data Product IDs exist
    if dataproduct_ids:
        dataproducts_response = await fetch_data_products_query(root, info, asset_ids=dataproduct_ids, lang=lang)
        if dataproducts_response.data:
            combined_assets.extend(dataproducts_response.data)

    if plugin_ids:
        plugins_response = await fetch_plugins_query(root, info, asset_ids=plugin_ids, lang=lang)
        if plugins_response.data:
            combined_assets.extend(plugins_response.data)
 
    return combined_assets
 
 
@check_roles_data_none(FetchUserAssetsOutput, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_user_assets(root, info, enterprise_id, lang):
    try:
        db_pool = await get_db_pool()
 
        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))
 
        favorite_query = """ SELECT favorites_assets FROM neump.favorites WHERE enterprise_id = $1 """
        recentlyused_query = """ SELECT assets FROM neump.provision WHERE name = $1 """
 
        async with db_pool.acquire() as connection:
            favorite_record = await connection.fetchrow(favorite_query, enterprise_id)
            recentlyused_record = await connection.fetchrow(recentlyused_query, enterprise_id)
 
            favorite_asset_ids = ([str(i) for i in favorite_record["favorites_assets"]] if favorite_record and favorite_record["favorites_assets"] else [])
            recentlyused_asset_ids = ([str(i) for i in recentlyused_record["assets"]][:3] if recentlyused_record and recentlyused_record["assets"] else [])
 
        # Fetch favorite assets (agents and MCPs)
        favorite_assets = await fetch_assets_by_type(root, info, favorite_asset_ids, lang)
 
        # Fetch recently used assets (agents and MCPs)
        recentlyused_assets = await fetch_assets_by_type(root, info, recentlyused_asset_ids, lang)
 
        data = UserAssetsModel(
            favorite_assets=favorite_assets,
            recentlyused_assets=recentlyused_assets
        )
        return FetchUserAssetsOutput(
            status_code=200,
            status_message="Success",
            data=data
        )
 
    except Exception as e:
        print(f"ERROR while Fetching User Assets: {str(e)}")
        return FetchUserAssetsOutput(
            status_code=500,
            status_message="Failed",
            data=None
        )
