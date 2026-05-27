from os import name

import pandas as pd
from schemas.graphql.recommendAgentsSchema import RecommendAgentsOutputSchema 
                                                   
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from resolvers.query.fetchAgentsQuery import fetch_agents_query
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER



async def get_neighbors_query(root, info, **kwargs):            
    db_pool = await get_db_pool()
    async with db_pool.acquire() as conn:
        row1 = await conn.fetch(
                    """
                    WITH user_items AS (
                    -- Expand user's assets into rows, then aggregate into a single array
                    SELECT array_agg(DISTINCT asset_id) AS assets
                    FROM (
                        SELECT unnest(p.assets) AS asset_id
                        FROM neump.provision p
                        WHERE p.name = $1
                            AND p.status IN ('In-cart', 'Deployed')
                        ) AS t
                    ),
                    neighbors AS (
                        -- Find all users who have overlapping assets with the target user
                        SELECT DISTINCT p.name
                        FROM neump.provision p
                        CROSS JOIN user_items ui
                        WHERE p.name <> $1
                        AND p.status IN ('In-cart', 'Deployed')
                        AND p.assets && ui.assets  -- array overlap with full asset set
                    ),
                    candidate_counts AS (
                        -- Collect candidate assets and exclude user's existing assets
                        SELECT a.asset_id, COUNT(*) AS cnt
                        FROM neump.provision p
                        JOIN neighbors n ON n.name = p.name
                        CROSS JOIN LATERAL unnest(p.assets) AS a(asset_id)
                        CROSS JOIN user_items ui
                        WHERE p.status IN ('In-cart', 'Deployed')
                        AND NOT a.asset_id = ANY(ui.assets)
                        GROUP BY a.asset_id
                    )
                    SELECT *
                    FROM candidate_counts
                    ORDER BY cnt DESC;
                    """,
                    kwargs.get('name'),
                )
    return row1

async def get_metadata_similar_agents_query_with_cold_start(root, info, **kwargs):
    db_pool = await get_db_pool()
    user_name = kwargs.get('name')
    user_department_id = kwargs.get('user_department_id')
    user_domain_ids = kwargs.get('user_domain_ids', [])

    async with db_pool.acquire() as conn:

        # Step 1️: Get user interacted assets
        user_assets = await conn.fetch(
            """
            SELECT unnest(p.assets) AS asset_id
            FROM neump.provision p
            WHERE p.name = $1
              AND p.status IN ('In-cart', 'Deployed')
              AND p.assets IS NOT NULL
            """,
            user_name
        )
        print("user assets data :",user_assets)

        # ---------------------------------------------------------
        # CASE 1: User has history → Content-based similarity
        # ---------------------------------------------------------
        if user_assets:
            print("hello from if !")

            result = await conn.fetch(
                """
                WITH user_assets AS (
                    SELECT unnest(p.assets) AS asset_id
                    FROM neump.provision p
                    WHERE p.name = $1
                      AND p.status IN ('In-cart', 'Deployed')
                      AND p.assets IS NOT NULL
                ),
                user_preferences AS (
                    SELECT
                        array_agg(DISTINCT ag.department_id) AS preferred_departments,
                        array_agg(DISTINCT d) AS preferred_domains,
                        array_agg(DISTINCT c) AS preferred_capabilities
                    FROM neump.agent ag
                    JOIN user_assets ua ON ua.asset_id = ag.asset_id
                    LEFT JOIN LATERAL unnest(ag.domain_ids) AS d ON TRUE
                    LEFT JOIN LATERAL unnest(ag.capabilities) AS c ON TRUE
                )
                SELECT ag.*,
                d.department_name AS preferred_departments,
                        dm.domain_name AS preferred_domains,
                                ag.capabilities AS preferred_capabilities
                FROM neump.agent ag
                JOIN neump.department d ON ag.department_id = d.department_id
                LEFT JOIN LATERAL unnest(ag.domain_ids) AS dom(domain_id) ON TRUE
                LEFT JOIN neump.domain dm ON dm.domain_id = dom.domain_id
                CROSS JOIN user_preferences up
                WHERE ag.asset_id NOT IN (
                    SELECT asset_id FROM user_assets
                )
                AND (
                        ag.department_id = ANY(up.preferred_departments)
                     OR ag.domain_ids && up.preferred_domains
                     OR ag.capabilities && up.preferred_capabilities
                )
                AND ag.is_active = TRUE
                AND ag.is_publish = TRUE
                LIMIT 10
                """,
                user_name
            )

            return result

        # ---------------------------------------------------------
        # CASE 2: True Cold Start → Fallback using user profile
        # ---------------------------------------------------------
        else:
            print("hello from else !")

            result = await conn.fetch(
                """
                SELECT DISTINCT
                    ag.*,                 -- all agent columns
                    d.department_name AS preferred_departments,
                    dm.domain_name AS preferred_domains,
                    ag.capabilities AS preferred_capabilities
                FROM neump.agent ag

                -- Join department table
                JOIN neump.department d
                    ON ag.department_id = d.department_id

                -- Unnest domain_ids and join domain table
                LEFT JOIN LATERAL unnest(ag.domain_ids) AS dom(domain_id) ON TRUE
                LEFT JOIN neump.domain dm
                    ON dm.domain_id = dom.domain_id

                WHERE
                    (
                        d.department_id = $1          -- user's department
                        OR dm.domain_id = ANY($2)      -- user's domain list
                    )
                AND ag.is_active = TRUE
                AND ag.is_publish = TRUE
                LIMIT 10;
                """,
                user_department_id,
                user_domain_ids
            )

            return result

@check_roles_data_list(RecommendAgentsOutputSchema, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def recommend_agents_query(root, info, **kwargs):
    print("recommend_agents_query called with args:", kwargs)
    user_name = kwargs.get("name")
    department_id= kwargs.get("department_id")
    domain_ids= domain_ids=kwargs.get("domain_ids", [])
    limit = 10
    # --- Step 1: Candidate generation ---
    collab_candidates = await get_neighbors_query(root, info, name=user_name)
    print(collab_candidates)
   
    # Metadata similarity (content-based)
    metadata_rows = await get_metadata_similar_agents_query_with_cold_start(root, info, name=user_name,limit=limit,department_id=department_id, domain_ids=domain_ids)
    print("mwtadata rows after calling get metadata similr query  dunction:",metadata_rows)
    
    metadata_candidates = {
        "department_id": ['Marketing'],
        "domain_ids": ['Analytics'],
        "capabilities": ["Data Processing"]
    }

    user_pref = {
        "preferred_departments": [],
        "preferred_domains": [],
        "preferred_capabilities": []
    }
    # Build user preferences from metadata_rows
    if metadata_rows:
        for row in metadata_rows:
            departments = row.get("preferred_departments", [])
            domains = row.get("preferred_domains", [])
            capabilities = row.get("preferred_capabilities", [])
            if departments:
                if isinstance(departments, list):
                    user_pref["preferred_departments"].extend(departments)
                else:
                    user_pref["preferred_departments"].append(departments)

            if domains:
                if isinstance(domains, list):
                    user_pref["preferred_domains"].extend(domains)
                else:
                    user_pref["preferred_domains"].append(domains)

            if capabilities:
                if isinstance(capabilities, list):
                    user_pref["preferred_capabilities"].extend(capabilities)
                else:
                    user_pref["preferred_capabilities"].append(capabilities)


        # Remove duplicates
        user_pref = {k: list(set(v)) for k, v in user_pref.items()}

    print("user prefrence : ",user_pref)
    # --- Step 3: Merge candidates and compute scores ---
    # Convert candidate lists to DataFrame for easier processing
    collab_df = pd.DataFrame(collab_candidates)
    print("\n\n\n", collab_df)
    print("collab_candidates:", collab_candidates)
    print("Type:", type(collab_candidates))
    collab_df = pd.DataFrame([dict(r) for r in collab_candidates])
    metadata_df = pd.DataFrame(metadata_candidates)  # if empty, will be handled
    print("\n \n metadat df  : ", metadata_df)

    # Compute normalized scores
    if not collab_df.empty:
        collab_df["collab_score"] = collab_df["cnt"] / collab_df["cnt"].max()
    else:
        collab_df["collab_score"] = []

    # Content-based scoring
    def overlap_score(candidate, user_pref):
        score = 0
        if candidate.get('department_id') in user_pref['preferred_departments']:
            score += 1
        score += len(set(candidate.get('domain_ids', [])) & set(user_pref['preferred_domains']))
        score += len(set(candidate.get('capabilities', [])) & set(user_pref['preferred_capabilities']))
        return score

    if not metadata_df.empty:
        print("inside metadat if")
        metadata_df["content_score"] = metadata_df.apply(lambda row: overlap_score(row, user_pref), axis=1)
        if metadata_df["content_score"].max() > 0:
            metadata_df["content_score"] = metadata_df["content_score"] / metadata_df["content_score"].max()
    else:
        print("inside metadat else ")
        metadata_df["content_score"] = []
    for df in [collab_df,metadata_df]:
        if not df.empty:
            df["popularity_score"] = 0.10

    # Merge all candidates
    merged_df = pd.concat([collab_df, metadata_df], ignore_index=True)
    merged_df = merged_df.fillna(0)  # missing scores -> 0

    # Compute final weighted score
    merged_df["final_score"] = (
        0.45 * merged_df["collab_score"] +
        0.45 * merged_df["content_score"] +
        0.10 * merged_df["popularity_score"]
    )

    # Sort by final score
    merged_df = merged_df.sort_values("final_score", ascending=False).head(limit)
    print(merged_df)

    final_recommendations = merged_df.to_dict(orient="records")
    print(final_recommendations)

    # Remove invalid asset_ids
    valid_recommendations = [
        r for r in final_recommendations
        if r.get("asset_id") and r.get("asset_id") != 0
    ]

    # If no valid recommendations → fallback
    db_pool = await get_db_pool()
    if isinstance(db_pool, DBConnectionError):
        raise Exception(str(db_pool.error))
    if not valid_recommendations:

        async with db_pool.acquire() as conn:
            fallback_rows = await conn.fetch("""
                SELECT asset_id
                FROM neump.agent
                WHERE est_roi > 40
                AND is_active = TRUE
                AND is_publish = TRUE
                ORDER BY est_roi DESC
                LIMIT 3
            """)

        valid_recommendations = [
            {
                "asset_id": r["asset_id"],
                "final_score": 0.5   # optional default score
            }
            for r in fallback_rows
        ]

    asset_details_list = []
    for agent in valid_recommendations:
        if 'asset_id' not in agent:
            asset_id = 'agent_1'
        else:
            asset_id = agent['asset_id']
        final_score = agent['final_score']
        final_score_percent = round(final_score * 100, 2)
        agent_details = await fetch_agents_query(root, info, asset_id=asset_id, lang=kwargs.get("lang", "en-English"))
        if agent_details and agent_details.data:
            agent_details.data[0]["final_score"] = final_score_percent  # Attach final score to agent details
            asset_details_list.append(agent_details.data[0])  # Assuming data is a list of agents
    
    translating_fields = ["name", "description", "capabilities", "catalog_data_name"]
    translated_data = await get_agents(asset_details_list, kwargs.get("lang", "en-English"), translating_fields)
            


    return RecommendAgentsOutputSchema(
        status_code=200,
        status_message="Success",
        data=translated_data
    )
