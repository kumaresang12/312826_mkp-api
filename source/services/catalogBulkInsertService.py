from typing import Any, Dict, List
import json
import os
import httpx
from pymilvus import FieldSchema, CollectionSchema, DataType, Collection, utility
from connector.database.milvusConnector import connect_to_milvus
from services.createAgentEmbeddingsService import generate_text_embedding

CATALOG_ID_FIELDS = {"catalog_id"}
CATALOG_DATA_ID_FIELDS = {"catalog_data_id"}
DEPARTMENT_ID_FIELDS = {"department_id"}
AGENT_ID_FIELDS = {"agent_id", "asset_id"}
ASSET_TYPE_ID_FIELDS = {"asset_type_id"}
DEFAULT_VALIDATION_ID_FIELDS = {"default_validation_id"}

ALLOWED_AGENT_COLUMNS = {
    "agent_type",
    "contribution_id",
    "name",
    "description",
    "audience",
    "version",
    "capabilities",
    "domain_ids",
    "department_id",
    "repo_url",
    "ecr_url",
    "branch",
    "agent_endpoint",
    "validation_status",
    "is_publish",
    "is_active",
    "a2a_compliant",
    "mcp_compliant",
    "time_saved_per_exec",
    "cost_per_exec",
    "est_roi",
    "est_time_per_month",
    "est_net_val_per_month",
    "created_by",
    "runtime",
    "deployed",
    "has_ui",
    "agentasmcp",
    "catalog_id",
    "catalog_data_id",
    "usage",
    "integration",
    "merge_ref",
    "industry_type_id",
    "is_global",
    "agent_protocol",
    "is_dependent",
    "dependent_asset_id",
    "is_standalone",
    "provider",
    "is_a2a",
}

def strip_fields(item: Dict[str, Any], fields_to_remove: set) -> Dict[str, Any]:
    return {k: v for k, v in item.items() if k not in fields_to_remove}

def normalize_to_list(value: Any) -> List[Dict[str, Any]]:
    if not value:
        return []
    if isinstance(value, dict):
        return [value]
    return [item for item in value if isinstance(item, dict)]

def remap_ids(value: Any, id_map: Dict[Any, int]) -> Any:
    if isinstance(value, list):
        return [id_map.get(item, item) for item in value]
    if value is None:
        return None
    return id_map.get(value, value)


async def insert_agent_milvus_embedding(
    agent_id: int,
    contribution_id: str,
    agent_data: Dict[str, Any] = None,
    auth_header: str = None
) -> Dict[str, Any]:
    """
    Insert agent manifest embedding into Milvus collection.
    This mirrors the logic from SuperadminMilvusInsertMutation.
    
    Args:
        agent_id: Agent ID (asset_id)
        contribution_id: Contribution UUID
        agent_data: Agent data dictionary for generating manifest if not found
        auth_header: Authorization header for API calls
    
    Returns:
        Dictionary with insertion status and details
    """
    try:
        # Construct collection_name from tenant if not provided
        print(auth_header, "auth header in milvus insertion")
        collection_name = os.getenv("MILVUS_COLLECTION", "default")
        
        print(f"[Milvus Service] Starting insertion for agent_id: {agent_id}, contribution_id: {contribution_id}")
        print(f"[Milvus Service] Using collection name: {collection_name}")
        
        # Connect to Milvus
        if not connect_to_milvus():
            return {
                "success": False,
                "message": "Milvus connection failed",
                "agent_id": agent_id
            }
        
        print(f"[Milvus Service] Connected to Milvus successfully")
        
        # Check if collection exists or create new one
        if utility.has_collection(collection_name):
            print(f"[Milvus Service] Using existing collection '{collection_name}'")
            collection = Collection(collection_name)
            collection.load()
        else:
            print(f"[Milvus Service] Creating new collection '{collection_name}'")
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
            print(f"[Milvus Service] Collection created and indexed successfully")
        
        asset_id = f"agent_{agent_id}"
        print(f"[Milvus Service] Using asset_id: {asset_id}")
        
        # Get CloudFront cookies if auth_header is provided
        cdn_url = os.getenv("CDN_URL", "").rstrip("/")
        
        if auth_header:
            print("*************************************************")
            getcookies_url = os.getenv("APP_URL") + "/riai/marketplace-api/getcookies"
            print(f"[Milvus Service] Fetching CloudFront cookies from: {getcookies_url}")
            print(f"[Milvus Service] Auth header value: {auth_header}")
            print(f"[Milvus Service] Auth header type: {type(auth_header)}")
            
            async with httpx.AsyncClient() as client:
                # auth_header should already be just the token (without "Bearer")
                # So we construct the full Authorization header here
                cookies_response = await client.get(
                    getcookies_url,
                    headers={"Authorization": f"Bearer {auth_header}"}
                )
                print(f"[Milvus Service] Response status: {cookies_response.status_code}")
                if cookies_response.status_code != 200:
                    print(f"[Milvus Service] WARNING: Failed to get cookies - Status {cookies_response.status_code}")
                    print(f"[Milvus Service] Response body: {cookies_response.text}")
                    signed_url = f"{cdn_url}/contribution/agent/{contribution_id}/manifest/manifest.json"
                else:
                    print(f"[Milvus Service] CloudFront cookies retrieved successfully")
                    cookies_data = cookies_response.json()
                    print(cookies_data)
                    signed_cookies = cookies_data.get("signed_cookies", {})
                    cf_key_pair = signed_cookies.get("CloudFront-Key-Pair-Id", "")
                    cf_policy = signed_cookies.get("CloudFront-Policy", "")
                    cf_signature = signed_cookies.get("CloudFront-Signature", "")
                    raw_url = f"{cdn_url}/contribution/agent/{contribution_id}/manifest/manifest.json"
                    signed_url = f"{raw_url}?Key-Pair-Id={cf_key_pair}&Policy={cf_policy}&Signature={cf_signature}"
        else:
            # No auth header provided, use direct URL
            print(f"[Milvus Service] No auth header provided, using direct CDN URL")
            signed_url = f"{cdn_url}/contribution/agent/{contribution_id}/manifest/manifest.json"
        
        print(f"[Milvus Service] Fetching manifest from CDN...")
        
        # Fetch manifest data
        manifest_data = None
        async with httpx.AsyncClient() as client:
            response = await client.get(
                signed_url,
                headers={"Accept": "application/json"}
            )
            if response.status_code == 200:
                manifest_data = response.json()
                print(f"[Milvus Service] Manifest fetched successfully from CDN, size: {len(str(manifest_data))} chars")
            else:
                print(f"[Milvus Service] WARNING: Manifest not found in S3 (status {response.status_code})")
        
        # If manifest not found in S3, generate one from agent_data
        if manifest_data is None:
            if agent_data is None:
                print(f"[Milvus Service] ERROR: Manifest not found and no agent_data provided to generate one")
                return {
                    "success": False,
                    "message": f"Manifest not found in S3 and no agent_data provided",
                    "agent_id": agent_id
                }
            
            print(f"[Milvus Service] Generating manifest from agent_data...")
            manifest_data = {
                "name": agent_data.get("name"),
                "version": agent_data.get("version", "1.0.0"),
                "description": agent_data.get("description", ""),
                "agent_type": agent_data.get("agent_type", "agent"),
                "contribution_id": str(contribution_id),
                "asset_id": agent_id,
                "capabilities": agent_data.get("capabilities", []),
                "audience": agent_data.get("audience", []),
                "domain_ids": agent_data.get("domain_ids", []),
                "department_id": agent_data.get("department_id"),
                "catalog_id": agent_data.get("catalog_id", []),
                "catalog_data_id": agent_data.get("catalog_data_id", []),
                "integration": agent_data.get("integration", []),
                "usage": agent_data.get("usage", {}),
                "source": {
                    "repoUrl": agent_data.get("repo_url", ""),
                    "branch": agent_data.get("branch", "main")
                },
                "runtime": agent_data.get("runtime", ""),
                "a2a_compliant": agent_data.get("a2a_compliant", False),
                "mcp_compliant": agent_data.get("mcp_compliant", False),
                "created_by": agent_data.get("created_by", ""),
                "metrics": {
                    "time_saved_per_exec": agent_data.get("time_saved_per_exec", 0),
                    "cost_per_exec": agent_data.get("cost_per_exec", 0),
                    "est_roi": agent_data.get("est_roi", 0),
                    "est_time_per_month": agent_data.get("est_time_per_month", 0),
                    "est_net_val_per_month": agent_data.get("est_net_val_per_month", 0)
                }
            }
            print(f"[Milvus Service] Generated manifest from agent_data, size: {len(str(manifest_data))} chars")
        
        # Generate embedding
        print(f"[Milvus Service] Generating embedding for manifest...")
        embedding = await generate_text_embedding(json.dumps(manifest_data, ensure_ascii=False))
        print(f"[Milvus Service] Embedding generated, dimension: {len(embedding)}")
        
        # Insert into Milvus
        print(f"[Milvus Service] Inserting data into Milvus collection...")
        collection.insert([
            [asset_id],
            [embedding],
        ])
        collection.flush()
        print(f"[Milvus Service] Data inserted and flushed successfully")
        print(f"[Milvus Service] Total entities in collection: {collection.num_entities}")
        
        collection.release()
        
        return {
            "success": True,
            "message": f"Embedding inserted successfully for agent_{agent_id}",
            "agent_id": agent_id,
            "collection_name": collection_name,
            "embedding_dimension": len(embedding)
        }
        
    except Exception as e:
        print(f"[Milvus Service] EXCEPTION: {str(e)}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "message": f"Exception: {str(e)}",
            "agent_id": agent_id
        }


async def bulk_insert_catalog_data_agents(pool, payload: Dict[str, Any], auth_header: str = None) -> Dict[str, Any]:
    catalog_items = normalize_to_list(payload.get("catalog"))
    print(f"Catalog Items: {catalog_items}")
    catalog_data_items = normalize_to_list(payload.get("catalog_data"))
    print(f"Catalog Data Items: {catalog_data_items}")
    department_items = normalize_to_list(payload.get("department_data") or payload.get("departments"))
    print(f"Department Items: {department_items}")
    asset_type_items = normalize_to_list(payload.get("asset_types"))
    print(f"Asset Type Items: {asset_type_items}")
    default_validation_items = normalize_to_list(payload.get("default_validations"))
    print(f"Default Validation Items: {default_validation_items}")
    agent_items = normalize_to_list(payload.get("agents_data"))
    print(f"Agent Items: {agent_items}")
    agent_auth_items = normalize_to_list(payload.get("agent_authentications"))
    print(f"Agent Authentication Items: {agent_auth_items}")
    runtime_config_items = normalize_to_list(payload.get("runtime_configuration_data"))
    print(f"Runtime Configuration Items: {runtime_config_items}")
    non_compliant_agent_items = normalize_to_list(payload.get("non_compliant_agents"))
    print(f"Non-Compliant Agent Items: {non_compliant_agent_items}")
    llm_config_items = normalize_to_list(payload.get("llm_config_data"))
    print(f"LLM Config Items: {llm_config_items}")

    catalog_id_map: Dict[Any, int] = {}
    catalog_data_id_map: Dict[Any, int] = {}
    department_id_map: Dict[Any, int] = {}
    agent_name_to_id_map: Dict[str, int] = {}
    inserted_catalog_ids: List[int] = []
    inserted_catalog_data_ids: List[int] = []
    inserted_department_ids: List[int] = []
    inserted_asset_type_ids: List[int] = []
    inserted_default_validation_ids: List[int] = []
    inserted_agent_ids: List[int] = []
    inserted_agent_auth_ids: List[int] = []
    inserted_runtime_config_ids: List[int] = []
    inserted_non_compliant_agent_ids: List[int] = []
    skipped_agents_invalid_department: List[Dict[str, Any]] = []
    inserted_llm_config_ids: List[int] = []
    milvus_insertion_results: List[Dict[str, Any]] = []

    # 1) Insert into neump.catalog
    print("Step 1: Inserting catalogs...")
    async with pool.acquire() as conn:
        for item in catalog_items:
            old_catalog_id = item.get("catalog_id")
            row = strip_fields(item, CATALOG_ID_FIELDS)
            print(row)
            new_catalog_id = await conn.fetchval(
                """
                INSERT INTO neump.catalog (catalog_name, catalog_description, is_active)
                VALUES ($1, $2, $3)
                RETURNING catalog_id
                """,
                row.get("catalog_name"),
                row.get("catalog_description"),
                row.get("is_active", True),
            )
            inserted_catalog_ids.append(new_catalog_id)
            if old_catalog_id is not None:
                catalog_id_map[old_catalog_id] = new_catalog_id
    print(f"Step 1 complete. Inserted {len(inserted_catalog_ids)} catalogs. Connection released.")

    # 2) Insert into neump.catalog_data
    print("Step 2: Inserting catalog_data...")
    async with pool.acquire() as conn:
        for item in catalog_data_items:
            old_catalog_data_id = item.get("catalog_data_id")
            row = strip_fields(item, CATALOG_DATA_ID_FIELDS)
            print(row, "catalog data row")
            mapped_catalog_id = remap_ids(row.get("catalog_id"), catalog_id_map)
            if not row.get("catalog_data_name") or mapped_catalog_id is None:
                continue
            new_catalog_data_id = await conn.fetchval(
                """
                INSERT INTO neump.catalog_data (catalog_id, catalog_data_name, is_active, icon, display_order)
                VALUES ($1, $2, $3, $4, $5)
                RETURNING catalog_data_id
                """,
                mapped_catalog_id,
                row.get("catalog_data_name"),
                row.get("is_active", True),
                row.get("icon"),
                row.get("display_order"),
            )
            inserted_catalog_data_ids.append(new_catalog_data_id)
            if old_catalog_data_id is not None:
                catalog_data_id_map[old_catalog_data_id] = new_catalog_data_id
    print(f"Step 2 complete. Inserted {len(inserted_catalog_data_ids)} catalog_data. Connection released.")

    # 3) Insert into neump.department
    print("Step 3: Inserting departments...")
    async with pool.acquire() as conn:
        for item in department_items:
            old_department_id = item.get("department_id")
            row = strip_fields(item, DEPARTMENT_ID_FIELDS)
            department_name = row.get("department_name")
            if not department_name:
                continue
            new_department_id = await conn.fetchval(
                """
                INSERT INTO neump.department (department_name, description, is_active)
                VALUES ($1, $2, $3)
                RETURNING department_id
                """,
                department_name,
                row.get("description"),
                row.get("is_active", True),
            )
            inserted_department_ids.append(new_department_id)
            if old_department_id is not None:
                department_id_map[old_department_id] = new_department_id
    print(f"Step 3 complete. Inserted {len(inserted_department_ids)} departments. Connection released.")

    # 4) Insert into neump.asset_type
    print("Step 4: Inserting asset_types...")
    async with pool.acquire() as conn:
        for item in asset_type_items:
            row = strip_fields(item, ASSET_TYPE_ID_FIELDS)
            asset_type_name = row.get("asset_type_name")
            if not asset_type_name:
                continue
            print(row, "asset_type row")
            new_asset_type_id = await conn.fetchval(
                """
                INSERT INTO neump.asset_type
                    (asset_type_name, description, is_active, image, reference_table_name, label)
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING asset_type_id
                """,
                asset_type_name,
                row.get("description"),
                row.get("is_active", True),
                row.get("image"),
                row.get("reference_table_name"),
                row.get("label"),
            )
            inserted_asset_type_ids.append(new_asset_type_id)
    print(f"Step 4 complete. Inserted {len(inserted_asset_type_ids)} asset_types. Connection released.")

    # 5) Insert into neump.default_department_validations
    print("Step 5: Inserting default_validations...")
    async with pool.acquire() as conn:
        for item in default_validation_items:
            row = strip_fields(item, DEFAULT_VALIDATION_ID_FIELDS)
            validation_name = row.get("validation_name")
            if not validation_name:
                continue
            print(row, "default_validation row")
            new_default_validation_id = await conn.fetchval(
                """
                INSERT INTO neump.default_department_validations
                    (validation_name, description, fix_suggestion, category, is_active,
                        is_mandatory, url, audience, asset_type, severity, contribution_type, validation_type)
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
                RETURNING default_validation_id
                """,
                validation_name,
                row.get("description"),
                row.get("fix_suggestion"),
                row.get("category"),
                row.get("is_active", True),
                row.get("is_mandatory", False),
                row.get("url"),
                row.get("audience"),
                row.get("asset_type"),
                row.get("severity"),
                row.get("contribution_type"),
                row.get("validation_type"),
            )
            inserted_default_validation_ids.append(new_default_validation_id)
    print(f"Step 5 complete. Inserted {len(inserted_default_validation_ids)} validations. Connection released.")

    # 6) Insert into neump.agent
    print("Step 6: Inserting agents...")
    async with pool.acquire() as conn:
        for item in agent_items:
            print("********************************************")
            print(f"Processing agent item: {item}")
            row = strip_fields(item, AGENT_ID_FIELDS)
            row["catalog_id"] = remap_ids(row.get("catalog_id"), catalog_id_map)
            row["catalog_data_id"] = remap_ids(row.get("catalog_data_id"), catalog_data_id_map)

            raw_department_id = row.get("department_id")
            print(f"Raw department ID: {raw_department_id}")

            row["department_id"] = 1
            row = {k: v for k, v in row.items() if k in ALLOWED_AGENT_COLUMNS}
            if not row.get("name"):
                continue
            print(row, "agent row after remapping and stripping")
            columns = list(row.keys())
            values = [row[c] for c in columns]
            placeholders = ", ".join(f"${i}" for i in range(1, len(values) + 1))
            print(f"Columns: {columns}")
            print(f"Values: {values}")
            new_agent_id = await conn.fetchval(
                f"""
                INSERT INTO neump.agent ({", ".join(columns)})
                VALUES ({placeholders})
                RETURNING agent_id
                """,
                *values,
            )
            print(f"Inserted agent with ID: {new_agent_id}")
            inserted_agent_ids.append(new_agent_id)
            # Map agent name to ID for agent_authentication foreign key
            agent_name = row.get("name")
            if agent_name:
                agent_name_to_id_map[agent_name] = new_agent_id
            
            # Insert agent embedding into Milvus if contribution_id exists
            contribution_id = item.get("contribution_id")
            # auth_header is passed as parameter to this function
            access_token = auth_header
            
            if contribution_id:
                print(f"Inserting Milvus embedding for agent {agent_name} (ID: {new_agent_id})")
                milvus_result = await insert_agent_milvus_embedding(
                    agent_id=new_agent_id,
                    contribution_id=str(contribution_id),
                    agent_data=item,  # Pass original agent data for manifest generation if needed
                    auth_header=access_token  # No auth header available in bulk insert context
                )
                print(f"Milvus result: {milvus_result}")
                milvus_insertion_results.append({
                    "agent_id": new_agent_id,
                    "agent_name": agent_name,
                    "contribution_id": str(contribution_id),
                    **milvus_result
                })
    print(f"Step 6 complete. Inserted {len(inserted_agent_ids)} agents. Connection released.")
    print(f"Agent name to ID map: {agent_name_to_id_map}")
    
    print("Step 7: Inserting LLM configs...")
    async with pool.acquire() as conn:
        for item in llm_config_items:
            print(f"Processing LLM config item: {item}")
            new_llm_config_id = await conn.fetchval(
                """
                INSERT INTO neump.llm_config (
                    agent_orchestrator_name, provider, model, model_description, endpoint, token
                )
                VALUES ($1, $2, $3, $4, $5, $6)
                RETURNING llm_id
                """,
                item.get("agent_orchestrator_name"),
                item.get("provider"),
                item.get("model"),
                item.get("model_description"),
                item.get("endpoint"),
                item.get("token"),
            )
            print(f"Inserted LLM config with ID: {new_llm_config_id}")
            inserted_llm_config_ids.append(new_llm_config_id)
        print(f"Step 7 complete. Inserted {len(inserted_llm_config_ids)} LLM configs. Connection released.")

    # 8) Insert into neump.agent_authentication
    print("Step 8: Inserting agent authentications...")
    async with pool.acquire() as conn:
        for item in agent_auth_items:
            print(f"Processing agent auth item: {item}")
            # Get agent_id from agent_name mapping first (newly inserted agents)
            agent_name = item.get("agent_name")
            agent_id = None
            
            # Prioritize looking up by agent_name in newly inserted agents
            if agent_name:
                agent_id = agent_name_to_id_map.get(agent_name)
            
            # Only use provided agent_id if name lookup failed and agent_id exists in input
            if agent_id is None:
                agent_id = item.get("agent_id")
            
            if agent_id is None:
                print(f"Skipping agent auth - no agent_id found for agent_name: {agent_name}")
                continue
            
            new_agent_auth_id = await conn.fetchval(
                """
                INSERT INTO neump.agent_authentication (
                    agent_type, agent_id, agent_name, auth_type,
                    username, password, client_id, client_secret, token_endpoint,
                    token, headers, client_scope, agentcard_endpoint
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
                RETURNING agent_authentication_id
                """,
                item.get("agent_type"),
                agent_id,
                agent_name,
                item.get("auth_type"),
                item.get("username"),
                item.get("password"),
                item.get("client_id"),
                item.get("client_secret"),
                item.get("token_endpoint"),
                item.get("token"),
                item.get("headers"),
                item.get("client_scope"),
                item.get("agentcard_endpoint"),
            )
            print(f"Inserted agent authentication with ID: {new_agent_auth_id}")
            inserted_agent_auth_ids.append(new_agent_auth_id)
    print(f"Step 8 complete. Inserted {len(inserted_agent_auth_ids)} agent authentications. Connection released.")

    # 9) Insert into neump.runtime_configuration
    print("Step 9: Inserting runtime configurations...")
    async with pool.acquire() as conn:
        for item in runtime_config_items:
            print(f"Processing runtime config item: {item}")
            new_runtime_id = await conn.fetchval(
                """
                INSERT INTO neump.runtime_configuration (
                    runtime_name, description, runtime_service, runtime_type,
                    cloud_provider, common_runtime_type, runtime_input_registration_details,
                    runtime_output_registration_details, namespace, status, is_active
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)
                RETURNING runtime_id
                """,
                item.get("runtime_name"),
                item.get("description"),
                item.get("runtime_service"),
                item.get("runtime_type"),
                item.get("cloud_provider"),
                item.get("common_runtime_type"),
                item.get("runtime_input_registration_details"),
                item.get("runtime_output_registration_details"),
                item.get("namespace"),
                item.get("status"),
                item.get("is_active", True),
            )
            print(f"Inserted runtime configuration with ID: {new_runtime_id}")
            inserted_runtime_config_ids.append(new_runtime_id)
    print(f"Step 9 complete. Inserted {len(inserted_runtime_config_ids)} runtime configurations. Connection released.")

    # 10) Insert into neump.non_compliant_agent
    print("Step 10: Inserting non-compliant agents...")
    async with pool.acquire() as conn:
        for item in non_compliant_agent_items:
            print(f"Processing non-compliant agent item: {item}")
            # Get agent_id from agent_name mapping first (newly inserted agents)
            agent_name = item.get("name")
            agent_id = None
            
            # Prioritize looking up by name in newly inserted agents
            if agent_name:
                agent_id = agent_name_to_id_map.get(agent_name)
            
            # Only use provided agent_id if name lookup failed
            if agent_id is None:
                agent_id = item.get("agent_id")
            
            if agent_id is None:
                print(f"Skipping non-compliant agent - no agent_id found for name: {agent_name}")
                continue
            
            new_non_compliant_id = await conn.fetchval(
                """
                INSERT INTO neump.non_compliant_agent (
                    agent_id, name, input_schema
                )
                VALUES ($1, $2, $3)
                RETURNING id
                """,
                agent_id,
                agent_name,
                item.get("input_schema"),
            )
            print(f"Inserted non-compliant agent with ID: {new_non_compliant_id}")
            inserted_non_compliant_agent_ids.append(new_non_compliant_id)
    print(f"Step 10 complete. Inserted {len(inserted_non_compliant_agent_ids)} non-compliant agents. Connection released.")

    print("All steps completed successfully!")

    return {
        "catalog_inserted_count": len(inserted_catalog_ids),
        "catalog_data_inserted_count": len(inserted_catalog_data_ids),
        "department_inserted_count": len(inserted_department_ids),
        "asset_type_inserted_count": len(inserted_asset_type_ids),
        "default_validation_inserted_count": len(inserted_default_validation_ids),
        "agents_inserted_count": len(inserted_agent_ids),
        "agent_auth_inserted_count": len(inserted_agent_auth_ids),
        "runtime_config_inserted_count": len(inserted_runtime_config_ids),
        "non_compliant_agent_inserted_count": len(inserted_non_compliant_agent_ids),
        "llm_config_inserted_count": len(inserted_llm_config_ids),
        "agents_skipped_invalid_department_count": len(skipped_agents_invalid_department),
        "agents_skipped_invalid_department": skipped_agents_invalid_department,
        "milvus_insertion_results": milvus_insertion_results,
        "milvus_successful_count": sum(1 for r in milvus_insertion_results if r.get("success")),
        "milvus_failed_count": sum(1 for r in milvus_insertion_results if not r.get("success")),
        "catalog_ids": inserted_catalog_ids,
        "catalog_data_ids": inserted_catalog_data_ids,
        "department_ids": inserted_department_ids,
        "asset_type_ids": inserted_asset_type_ids,
        "default_validation_ids": inserted_default_validation_ids,
        "agent_ids": inserted_agent_ids,
        "agent_auth_ids": inserted_agent_auth_ids,
        "runtime_config_ids": inserted_runtime_config_ids,
        "non_compliant_agent_ids": inserted_non_compliant_agent_ids,
        "llm_config_ids": inserted_llm_config_ids,
    }
