from typing import List
import os
from pymilvus import Collection
from connector.database.milvusConnector import connect_to_milvus
from services.createAgentEmbeddingsService import generate_query_embedding
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogSearchSchema import CatalogSearchResponse, CatalogSearchResult
from services.auth.check_kcrole_settings import check_roles_status
from services.auth.contibution_roles import REVIEWER, CONTRIBUTOR, ADMIN, USER

MILVUS_COLLECTION = os.getenv("MILVUS_COLLECTION")
TOP_K = 5
SCORE_THRESHOLD = 0.74

EMBEDDING_DEPLOYMENT = os.getenv("AZURE_OPENAI_EMBEDDING_DEPLOYMENT")


@check_roles_status(CatalogSearchResponse, USER, CONTRIBUTOR, REVIEWER, ADMIN)
async def catalog_semantic_search(root, info, query: str):
    try:
        # ---------- Milvus connection ----------
        if not await connect_to_milvus():
            return CatalogSearchResponse(
                status_code=500,
                status_message="Failed to connect to Milvus",
                search_result=[]
            )

        collection = Collection(MILVUS_COLLECTION)
        collection.load()

        # ---------- Generate embedding ----------
        query_vector = await generate_query_embedding(query)
        if not query_vector:
            collection.release()
            raise ValueError("Empty embedding returned from embedding service")

        # ---------- Vector search ----------
        results = collection.search(
            data=[query_vector],
            anns_field="embedding",
            param={
                "metric_type": "COSINE",
                "params": {"ef": 128}
            },
            limit=TOP_K,
            output_fields=["asset_id"]
        )
        print(results)

        if not results or not results[0]:
            collection.release()
            return CatalogSearchResponse(
                status_code=0,
                status_message="No results found",
                search_result=[]
            )

        # ---------- Score filtering ----------
        filtered_hits = [hit for hit in results[0] if hit.score >= SCORE_THRESHOLD]
        print(filtered_hits)

        if not filtered_hits:
            collection.release()
            return CatalogSearchResponse(
                status_code=0,
                status_message=f"No results above score threshold ({SCORE_THRESHOLD})",
                search_result=[]
            )

        # ---------- Extract asset_ids ----------
        asset_ids = [hit.entity.get("asset_id") for hit in filtered_hits]

        # ---------- Group asset_ids by prefix (table name) ----------
        table_to_ids = {}
        for asset_id in asset_ids:
            prefix = asset_id.split("_")[0]  # table name is prefix
            table_to_ids.setdefault(prefix, []).append(asset_id)

        # ---------- Fetch metadata from Postgres ----------
        db_pool = await get_db_pool()
        if isinstance(db_pool, DBConnectionError):
            collection.release()
            raise Exception(str(db_pool.error))

        row_map = {}
        async with db_pool.acquire() as conn:
            for table_name, ids in table_to_ids.items():
                published_col = "is_publish" if table_name in ['agent'] else "published"
                rows = await conn.fetch(f"SELECT asset_id, name, description FROM neump.{table_name} WHERE asset_id = ANY($1) AND {published_col} = true", ids)
                row_map.update({row["asset_id"]: row for row in rows})

                #rows = await conn.fetch(
                #    f"""
                #    SELECT asset_id, name, description
                #    FROM neump.{table_name}
                #    WHERE asset_id = ANY($1)
                #    """,
                #    ids
                #)
                #row_map.update({row["asset_id"]: row for row in rows})

        # ---------- Build response (Milvus order preserved) ----------
        search_result = [
            CatalogSearchResult(
                asset_id=hit.entity.get("asset_id"),
                name=row_map[hit.entity.get("asset_id")]["name"],
                description=row_map[hit.entity.get("asset_id")]["description"],
                score=hit.score
            )
            for hit in filtered_hits
            if hit.entity.get("asset_id") in row_map
        ]

        collection.release()
        print(search_result)

        return CatalogSearchResponse(
            status_code=200,
            status_message="Success",
            search_result=search_result
        )

    except Exception as e:
        return CatalogSearchResponse(
            status_code=500,
            status_message=str(e),
            search_result=[]
        )

