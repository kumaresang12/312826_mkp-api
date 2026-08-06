from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import FetchPluginOutput
from fastapi.encoders import jsonable_encoder
import json
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER


@check_roles_data_list(FetchPluginOutput, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_plugins_query(root, info, **kwargs):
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

        # inputs
        asset_id = str(asset_id).strip() if asset_id is not None else None

        if isinstance(asset_ids, (list, tuple)):
            asset_ids = [str(v).strip() for v in asset_ids if v is not None and str(v).strip()]
        else:
            asset_ids = None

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

        # Only return active and published rows in the plugin table.
        where_clauses = ["a.active = TRUE", "a.published = TRUE"]
        params = []

        if asset_id:
            where_clauses.append(f"a.asset_id::text = ${len(params) + 1}")
            params.append(asset_id)
        else:
            if asset_ids:
                where_clauses.append(f"a.asset_id::text = ANY(${len(params) + 1}::text[])")
                params.append(asset_ids)

            if catalog_data_id is not None:
                where_clauses.append(f"${len(params) + 1} = ANY(a.catalog_data)")
                params.append(catalog_data_id)

            if catalog_id is not None:
                where_clauses.append(
                    f"EXISTS (SELECT 1 FROM neump.catalog_data cd "
                    f"WHERE cd.catalog_id = ${len(params) + 1} "
                    f"AND cd.catalog_data_id = ANY(a.catalog_data))"
                )
                params.append(catalog_id)

        where_sql = " AND ".join(where_clauses)
        total_count = None

        async with db_pool.acquire() as connection:
            # Total count only for paginated listing
            if not asset_id and not asset_ids:
                count_query = f"SELECT COUNT(*) FROM neump.plugin a WHERE {where_sql}"
                total_count = await connection.fetchval(count_query, *params)

            query = f"""
            SELECT
                a.*,
                COALESCE(
                    (
                        SELECT json_agg(cd.catalog_data_name)
                        FROM neump.catalog_data cd
                        WHERE cd.catalog_data_id = ANY(a.catalog_data)
                    ),
                    '[]'
                ) AS catalog_data_names
            FROM neump.plugin a
            WHERE {where_sql}
            ORDER BY a.asset_id::text ASC
            """

            if not asset_id and not asset_ids and limit is not None:
                offset = (page - 1) * limit
                query = f"{query} LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
                params.extend([limit, offset])

            records = await connection.fetch(query, *params)

        plugins = jsonable_encoder([
            {
                **dict(r),
                "catalog_data_names": json.loads(dict(r)["catalog_data_names"])
                if isinstance(dict(r).get("catalog_data_names"), str)
                else dict(r).get("catalog_data_names"),
            }
            for r in records
        ])

        # Preserve requested order for asset_ids (e.g. semantic-search ranking)
        if asset_ids:
            by_id = {str(p.get("asset_id")): p for p in plugins}
            ordered = [by_id.get(str(i)) for i in asset_ids]
            plugins = [p for p in ordered if p]

        if total_count is None:
            total_count = len(plugins)

        translating_fields = ["name", "description", "capabilities", "catalog_data_names"]
        translated_data = await get_agents(plugins, lang, translating_fields)

        return FetchPluginOutput(
            status_code=200,
            status_message="Success",
            total_count=total_count,
            data=translated_data,
        )
    except Exception as e:
        print(f"ERROR while Fetching Plugins Data: {str(e)}")
        return FetchPluginOutput(
            status_code=500,
            status_message="Failed",
            total_count=0,
            data=[],
        )