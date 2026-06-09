import graphene
import os
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.catalogBulkInsertSchema import (
    CatalogBulkInsertInput,
    CatalogBulkInsertResponseType,
)
from services.catalogBulkInsertService import bulk_insert_catalog_data_agents
import requests

class CatalogBulkInsert(graphene.Mutation):
    class Arguments:
        input = CatalogBulkInsertInput(required=True)

    Output = CatalogBulkInsertResponseType

    async def mutate(self, info, input):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            payload = dict(input)
            catalog_value = payload.get("catalog", {}) or {}
            catalog_data_value = payload.get("catalog_data", []) or []
            department_data_value = payload.get("department_data", []) or []
            asset_types_value = payload.get("asset_type_data", []) or []
            default_validations_value = payload.get("default_validations_data", []) or []
            agents_value = payload.get("agents", []) or []
            non_compliant_agents_value = payload.get("non_compliant_agents", []) or []
            agent_authentications_value = payload.get("agent_authentications", []) or []
            runtime_configuration_data_value = payload.get("runtime_configuration_data", []) or []
            llm_config_data_value = payload.get("llm_config_data") or []

            normalized_payload = {
                "catalog": [catalog_value] if isinstance(catalog_value, dict) else (catalog_value or []),
                "catalog_data": [catalog_data_value] if isinstance(catalog_data_value, dict) else catalog_data_value,
                "department_data": [department_data_value] if isinstance(department_data_value, dict) else department_data_value,
                "asset_types": [asset_types_value] if isinstance(asset_types_value, dict) else asset_types_value,
                "default_validations": [default_validations_value] if isinstance(default_validations_value, dict) else default_validations_value,
                "agents_data": [agents_value] if isinstance(agents_value, dict) else agents_value,
                "non_compliant_agents": [non_compliant_agents_value] if isinstance(non_compliant_agents_value, dict) else non_compliant_agents_value,
                "agent_authentications": [agent_authentications_value] if isinstance(agent_authentications_value, dict) else agent_authentications_value,
                "runtime_configuration_data": [runtime_configuration_data_value] if isinstance(runtime_configuration_data_value, dict) else runtime_configuration_data_value,
                "llm_config_data": [llm_config_data_value] if isinstance(llm_config_data_value, dict) else llm_config_data_value,
            }

            print(f"Normalized Payload: {normalized_payload}")
            
            # Extract user's token from the request instead of generating service account token
            # The /getcookies endpoint requires a user token, not service account token
            auth_header = None
            try:
                print(f"[DEBUG] info.context type: {type(info.context)}")
                print(f"[DEBUG] info.context keys: {info.context.keys() if hasattr(info.context, 'keys') else 'N/A'}")
                
                # Try different ways to access the request
                request = None
                if isinstance(info.context, dict):
                    request = info.context.get("request")
                elif hasattr(info.context, "request"):
                    request = info.context.request
                else:
                    request = info.context
                
                print(f"[DEBUG] request type: {type(request)}")
                print(f"[DEBUG] request has headers: {hasattr(request, 'headers')}")
                
                if request and hasattr(request, 'headers'):
                    # Print all headers for debugging
                    print(f"[DEBUG] Available headers: {dict(request.headers) if hasattr(request.headers, 'items') else 'Cannot list'}")
                    
                    # Try to get Authorization header (user's token from frontend)
                    user_auth = request.headers.get("Authorization") or request.headers.get("authorization")
                    if user_auth:
                        # Extract just the token part (remove "Bearer " prefix if present)
                        if user_auth.startswith("Bearer "):
                            auth_header = user_auth.replace("Bearer ", "", 1)
                        else:
                            auth_header = user_auth
                        print(f"Using user token from request: {auth_header[:20]}...")
                    else:
                        print("Warning: No Authorization header found in request, proceeding without auth")
                else:
                    print("Warning: Could not access request headers, proceeding without auth")
            except Exception as e:
                print(f"Could not extract user token: {e}")
                import traceback
                traceback.print_exc()
                print("Proceeding without authentication - manifests will be generated from agent data")

            result = await bulk_insert_catalog_data_agents(db_pool, normalized_payload, auth_header)

            return CatalogBulkInsertResponseType(
                status_code=200,
                status_message="Inserted successfully",
                data=result,
            )

        except Exception as e:
            print(f"ERROR while bulk inserting catalog data and agents: {str(e)}")
            return CatalogBulkInsertResponseType(
                status_code=500,
                status_message="Failed",
                data={"error": str(e)},
            )

