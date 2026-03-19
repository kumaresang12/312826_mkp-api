from resolvers.query.fetchAgentsQuery import fetch_agents_query
from resolvers.query.fetchMCPsQuery import fetch_mcps_query
from resolvers.query.fetchProductsQuery import fetch_products_query
from resolvers.query.fetchSkillsQuery import fetch_skills_query
from resolvers.query.fetchMethodsQuery import fetch_methods_query

from services.featuredAgentService import calculate_top3
from schemas.graphql.catalogueSchemas import FeaturedAssetsOutput


async def featured_assets_query(root, info, **kwargs):
    try:
        agents_res = await fetch_agents_query(root, info)
        mcps_res = await fetch_mcps_query(root, info)
        products_res = await fetch_products_query(root, info)
        skills_res = await fetch_skills_query(root, info)
        methods_res = await fetch_methods_query(root, info)

        agents_top = calculate_top3(agents_res.data or [])
        mcps_top = calculate_top3(mcps_res.data or [])
        products_top = calculate_top3(products_res.data or [])
        skills_top = calculate_top3(skills_res.data or [])
        methods_top = calculate_top3(methods_res.data or [])

        return FeaturedAssetsOutput(
            status_code=200,
            status_message="Success",
            data={
                "agent": agents_top,
                "mcp": mcps_top,
                "product": products_top,
                "skill": skills_top,
                "method": methods_top
            }
        )

    except Exception as e:
        print(f"ERROR while Fetching Featured Assets: {str(e)}")
        return FeaturedAssetsOutput(
            status_code=500,
            status_message="Failed",
            data=None
        )