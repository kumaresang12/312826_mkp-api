import graphene
from pymilvus import FieldSchema, CollectionSchema, DataType, Collection, utility
from connector.database.milvusConnector import connect_to_milvus
from schemas.graphql.superadminMilvusInsertSchema import superadminMilvusInsertOutputSchema
from services.createAgentEmbeddingsService import generate_text_embedding
import json
import os
import httpx


class SuperadminMilvusInsertMutation(graphene.Mutation):

    class Arguments:
        collection_name = graphene.String(default_value="test")
        contribution_id = graphene.String(required=True)
        agent_id = graphene.Int(required=True)

    Output = superadminMilvusInsertOutputSchema

    async def mutate(self, info, contribution_id, agent_id, collection_name="test"):
        try:
            print(f"[Milvus Insert] Starting mutation for agent_id: {agent_id}, contribution_id: {contribution_id}")
            
            if not connect_to_milvus():
                print("[Milvus Insert] ERROR: Milvus connection failed")
                return superadminMilvusInsertOutputSchema(
                    status_code=500,
                    message="Milvus connection failed",
                    collection_name=None,
                    num_fields=None,
                    embedding_dimension=None
                )
                
            print(f"[Milvus Insert] Connected to Milvus successfully")
            
            # Check if collection already exists
            if utility.has_collection(collection_name):
                print(f"[Milvus Insert] Collection '{collection_name}' already exists, using existing collection")
                # Use existing collection
                collection = Collection(collection_name)
                collection.load()
            else:
                print(f"[Milvus Insert] Creating new collection '{collection_name}'")
                # Create new collection
                fields = [
                    FieldSchema(name="asset_id", dtype=DataType.VARCHAR, max_length=100, is_primary=True, auto_id=False),
                    FieldSchema(name="embedding", dtype=DataType.FLOAT_VECTOR, dim=1536)
                ]

                schema = CollectionSchema(fields=fields)
                collection = Collection(name=collection_name, schema=schema)
                
                collection.create_index(
                    field_name="embedding",
                    index_params={"metric_type": "COSINE", "index_type": "HNSW", "params": {"M": 16, "efConstruction": 200}}
                )
                
                collection.load()
                print(f"[Milvus Insert] Collection created and indexed successfully")

            asset_id = f"agent_{agent_id}"
            print(f"[Milvus Insert] Using asset_id: {asset_id}")

            # Get authorization token from request context
            request = info.context.get("request")
            auth_header = request.headers.get("authorization", "") if request else ""
            
            if not auth_header:
                print("[Milvus Insert] ERROR: No Authorization header found")
                raise Exception("Authorization header is required")
            
            print(f"[Milvus Insert] Authorization header found")
            
            # Fetch CloudFront cookies from getcookies API
            api_base_url = os.getenv("API_BASE_URL", "https://reinvention-marketplace.gvsmb.com/riai/marketplace-api")
            getcookies_url = f"{api_base_url}/getcookies"
            
            print(f"[Milvus Insert] Fetching CloudFront cookies from: {getcookies_url}")
            
            async with httpx.AsyncClient() as client:
                cookies_response = await client.get(
                    getcookies_url,
                    headers={"Authorization": auth_header}
                )
                
                if cookies_response.status_code != 200:
                    print(f"[Milvus Insert] ERROR: Failed to get cookies - Status {cookies_response.status_code}")
                    raise Exception(f"Failed to fetch CloudFront cookies: {cookies_response.status_code}")
                
                cookies_data = cookies_response.json()
                signed_cookies = cookies_data.get("signed_cookies", {})
                
                cf_key_pair = signed_cookies.get("CloudFront-Key-Pair-Id", "")
                cf_policy = signed_cookies.get("CloudFront-Policy", "")
                cf_signature = signed_cookies.get("CloudFront-Signature", "")
                
                print(f"[Milvus Insert] CloudFront cookies retrieved: Key-Pair={bool(cf_key_pair)}, Policy={bool(cf_policy)}, Signature={bool(cf_signature)}")
            
            # Fetch manifest from CDN with signed URL
            cdn_url = os.getenv("CDN_URL", "").rstrip("/")
            raw_url = f"{cdn_url}/contribution/agent/{contribution_id}/manifest/manifest.json"
            signed_url = f"{raw_url}?Key-Pair-Id={cf_key_pair}&Policy={cf_policy}&Signature={cf_signature}"
            
            print(f"[Milvus Insert] CDN URL: {cdn_url}")
            print(f"[Milvus Insert] Fetching manifest from signed URL...")
            
            # Fetch manifest data
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    signed_url,
                    headers={"Accept": "application/json"}
                )
                if response.status_code != 200:
                    print(f"[Milvus Insert] ERROR: Fetch failed with status {response.status_code}")
                    raise Exception(f"Fetch failed: {response.status_code} {response.reason_phrase} {response.text}")
                
                manifest_data = response.json()
                print(f"[Milvus Insert] Manifest fetched successfully, size: {len(str(manifest_data))} chars")

            # Generate embedding
            print(f"[Milvus Insert] Generating embedding for manifest...")
            embedding = await generate_text_embedding(json.dumps(manifest_data, ensure_ascii=False))
            print(f"[Milvus Insert] Embedding generated, dimension: {len(embedding)}")

            # Insert into Milvus
            print(f"[Milvus Insert] Inserting data into Milvus collection...")
            collection.insert([
                [asset_id],
                [embedding],
            ])
            collection.flush()
            print(f"[Milvus Insert] Data inserted and flushed successfully")
            print(f"[Milvus Insert] Total entities in collection: {collection.num_entities}")
            
            collection.release()

            return superadminMilvusInsertOutputSchema(
                status_code=200,
                message=f"Collection '{collection_name}' created and data inserted for agent_{agent_id}"
            )

        except Exception as e:
            print(f"[Milvus Insert] EXCEPTION: {str(e)}")
            import traceback
            traceback.print_exc()
            return superadminMilvusInsertOutputSchema(
                status_code=500,
                message=str(e)
            )

