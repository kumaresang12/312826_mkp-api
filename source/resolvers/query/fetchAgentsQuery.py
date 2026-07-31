from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import Agent, FetchAgentsOutput
from fastapi.encoders import jsonable_encoder
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER
import json

@check_roles_data_list(FetchAgentsOutput, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_agents_query(root, info, **kwargs):
    try:
        db_pool = await get_db_pool()

        if isinstance(db_pool, DBConnectionError):
            raise Exception(str(db_pool.error))

        asset_id = kwargs.get("asset_id")
        asset_ids = kwargs.get("asset_ids")
        lang = kwargs.get("lang", "en-English")
        page = kwargs.get("page")
        limit = kwargs.get("limit")
        catalog_id = kwargs.get("catalog_id")
        catalog_data_id = kwargs.get("catalog_data_id")
        audience = kwargs.get("audience")
        tenant_code = kwargs.get("tenant_code")
        tenant_id = 0

        if tenant_code:
            async with db_pool.acquire() as connection:
                query = "SELECT id FROM hierarchy_app.tenant WHERE code = $1"
                tenant_id = await connection.fetchval(query, tenant_code)
                print(f"Tenant ID for tenant_code '{tenant_code}': {tenant_id}")

        # Normalize inputs
        asset_id = str(asset_id).strip() if asset_id is not None else None

        if isinstance(asset_ids, (list, tuple)):
            asset_ids = [str(v).strip() for v in asset_ids if v is not None and str(v).strip()]
        else:
            asset_ids = None

        if isinstance(audience, (list, tuple)):
            audience = [str(v).strip() for v in audience if v is not None and str(v).strip()]
        else:
            audience = None

        try:
            page = int(page) if page is not None else 1
        except (TypeError, ValueError):
            page = 1

        try:
            limit = int(limit) if limit is not None else None
        except (TypeError, ValueError):
            limit = None

        try:
            catalog_id = int(catalog_id) if catalog_id is not None else None
        except (TypeError, ValueError):
            catalog_id = None

        try:
            catalog_data_id = int(catalog_data_id) if catalog_data_id is not None else None
        except (TypeError, ValueError):
            catalog_data_id = None

        if page < 1:
            page = 1
        if limit is not None and limit < 1:
            limit = None

        where_clauses = ["a.is_active = TRUE", "a.is_publish = TRUE"]
        params = []

        if asset_id:
            where_clauses.append(f"a.asset_id::text = ${len(params) + 1}")
            params.append(asset_id)
        else:
            if asset_ids:
                where_clauses.append(f"a.asset_id::text = ANY(${len(params) + 1}::text[])")
                params.append(asset_ids)

            if audience:
                where_clauses.append(f"a.audience && ${len(params) + 1}::varchar[]")
                params.append(audience)

            if catalog_id is not None and catalog_data_id is not None:
                where_clauses.append(f"${len(params) + 1} = ANY(a.catalog_id)")
                params.append(catalog_id)
                where_clauses.append(f"${len(params) + 1} = ANY(a.catalog_data_id)")
                params.append(catalog_data_id)

        where_sql = " AND ".join(where_clauses)
        total_count = None

        async with db_pool.acquire() as connection:
            # Total count only makes sense for normal paginated listing.
            if not asset_id and not asset_ids:
                count_query = f"SELECT COUNT(*) FROM neump.agent a WHERE {where_sql}"
                total_count = await connection.fetchval(count_query, *params)

            query = f"""
            SELECT
                a.*,
                COALESCE(
                    (
                        SELECT json_agg(cd.catalog_data_name)
                        FROM neump.catalog_data cd
                        WHERE cd.catalog_data_id = ANY(a.catalog_data_id)
                    ),
                    '[]'
                ) AS catalog_data_names,
                COALESCE(
                    (
                        SELECT json_agg(hn.name)
                        FROM hierarchy_app.hierarchy_node hn
                        WHERE hn.id = ANY(a.node_id) AND hn.tenant_id = {tenant_id}
                    ),
                    '[]'
                ) AS node_names
            FROM neump.agent a
            WHERE {where_sql}
            ORDER BY a.agent_id ASC
            """

            if not asset_id and not asset_ids and limit is not None:
                offset = (page - 1) * limit
                query = f"{query} LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
                params.extend([limit, offset])

            records = await connection.fetch(query, *params)

        # ✅ Convert UUID values to string
        agents = jsonable_encoder([{**dict(r), "catalog_data_names": json.loads(dict(r)["catalog_data_names"]) if isinstance(dict(r).get("catalog_data_names"), str) else dict(r).get("catalog_data_names")} for r in records])
        agents = jsonable_encoder([{**dict(r), "node_names": json.loads(dict(r)["node_names"]) if isinstance(dict(r).get("node_names"), str) else dict(r).get("node_names")} for r in agents])

        # Preserve requested order for asset_ids (e.g. semantic search results ranking)
        if asset_ids:
            by_id = {str(a.get("asset_id")): a for a in agents}
            ordered = [by_id.get(str(i)) for i in asset_ids]
            agents = [a for a in ordered if a]

        if total_count is None:
            total_count = len(agents)

        translating_fields = ["name", "description", "capabilities", "catalog_data_names"]
        translated_data = await get_agents(agents, lang, translating_fields)

        return FetchAgentsOutput(
            status_code=200,
            status_message="Success",
            total_count=total_count,
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Agents Data: {str(e)}")

        return FetchAgentsOutput(
            status_code=500,
            status_message="Failed",
            total_count=0,
            data=[]
        )
