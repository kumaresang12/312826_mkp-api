from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogueSchemas import Skill, FetchSkillOutput
from fastapi.encoders import jsonable_encoder
from services.languageTranslationService import get_agents
from services.auth.check_kcrole_settings import check_roles_data_list
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER
import json

@check_roles_data_list(FetchSkillOutput, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def fetch_skills_query(root, info, **kwargs):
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
        project_id = kwargs.get("project_id")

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

        try:
            project_id = int(project_id) if project_id is not None else None
        except (TypeError, ValueError):
            project_id = None

        if page < 1:
            page = 1
        if limit is not None and limit < 1:
            limit = None

        # where_clauses = ["s.is_active = TRUE", "s.is_publish = TRUE"]
        where_clauses = ["s.active = TRUE", "s.published = TRUE"]
        params = []

        if asset_id:
            where_clauses.append(f"s.asset_id::text = ${len(params) + 1}")
            params.append(asset_id)
        else:
            if asset_ids:
                where_clauses.append(f"s.asset_id::text = ANY(${len(params) + 1}::text[])")
                params.append(asset_ids)

            if audience:
                where_clauses.append(f"s.audience && ${len(params) + 1}::varchar[]")
                params.append(audience)

            if catalog_id is not None and catalog_data_id is not None:
                where_clauses.append(f"${len(params) + 1} = ANY(s.catalog)")
                params.append(catalog_id)
                where_clauses.append(f"${len(params) + 1} = ANY(s.catalog_data)")
                params.append(catalog_data_id)

            if project_id is not None:
                where_clauses.append(f"${len(params) + 1} = ANY(s.project_ids)")
                params.append(project_id)

        where_sql = " AND ".join(where_clauses)
        total_count = None

        async with db_pool.acquire() as connection:
            # Total count only makes sense for normal paginated listing.
            if not asset_id and not asset_ids:
                count_query = f"SELECT COUNT(*) FROM neump.skill s WHERE {where_sql}"
                total_count = await connection.fetchval(count_query, *params)

            query = f"""
            SELECT
                s.*, s.catalog_data AS catalog_data_id, s.catalog AS catalog_id,
                COALESCE(
                    (
                        SELECT json_agg(cd.catalog_data_name)
                        FROM neump.catalog_data cd
                        WHERE cd.catalog_data_id = ANY(s.catalog_data)
                    ),
                    '[]'
                ) AS catalog_data_names
            FROM neump.skill s
            WHERE {where_sql}
            ORDER BY s.id ASC
            """

            if not asset_id and not asset_ids and limit is not None:
                offset = (page - 1) * limit
                query = f"{query} LIMIT ${len(params) + 1} OFFSET ${len(params) + 2}"
                params.extend([limit, offset])

            records = await connection.fetch(query, *params)

        # Convert UUID values to string
        skills = jsonable_encoder([{**dict(r), "catalog_data_names": json.loads(dict(r)["catalog_data_names"]) if isinstance(dict(r).get("catalog_data_names"), str) else dict(r).get("catalog_data_names")} for r in records])

        # Preserve requested order for asset_ids (e.g. semantic search results ranking)
        if asset_ids:
            by_id = {str(s.get("asset_id")): s for s in skills}
            ordered = [by_id.get(str(i)) for i in asset_ids]
            skills = [s for s in ordered if s]

        if total_count is None:
            total_count = len(skills)

        translating_fields = ["name", "description", "capabilities", "catalog_data_names"]
        translated_data = await get_agents(skills, lang, translating_fields)

        return FetchSkillOutput(
            status_code=200,
            status_message="Success",
            total_count=total_count,
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while Fetching Skills Data: {str(e)}")

        return FetchSkillOutput(
            status_code=500,
            status_message="Failed",
            total_count=0,
            data=[]
        )
