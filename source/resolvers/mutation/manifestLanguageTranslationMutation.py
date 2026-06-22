import graphene
import json
import os
from graphql import GraphQLError
from services.contributeService import fetch_from_object_store, _normalize_manifest_payload, upload_to_object_store
from services.internala2aAgentClient import internal_a2a_agent_client, parse_structured_text, resolve_translation_entry
from schemas.graphql.manifestLanguageTranslationSchema import ManifestLanguageTranslationSchema

class ManifestLanguageTranslationMutation(graphene.Mutation):

    class Arguments:
        contribution_id = graphene.String(required=True)
        asset_type = graphene.String(required=True)  # agent or mcp
        target_language = graphene.List(graphene.String, required=True)

    Output = ManifestLanguageTranslationSchema

    async def mutate(self, info, **kwargs):
        try:
            print("inside manifest language translation mutation")
            contribution_id = kwargs.get("contribution_id")
            asset_type = kwargs.get("asset_type")
            target_language = kwargs.get("target_language")
            store_paths = [
                f"contribution/{asset_type}/{contribution_id}/manifest/manifest.json",
                f"contribution/{asset_type}/{contribution_id}/policies/documentation/wiki.txt"
            ]
            for file_path in store_paths:
                print(f"Fetching data for {file_path} from object store...")
                split_path = file_path.split("/")
                file_name = split_path.pop()
                localized_file_path = "/".join(split_path)
                fetched_data_raw = await fetch_from_object_store(file_path=file_path, file_name=file_name)
                fetched_data_str = ""
                if file_name.endswith("txt"):
                    content_type = "text/plain"
                    if isinstance(fetched_data_raw, dict):
                        if "content" in fetched_data_raw:
                            fetched_data_str = fetched_data_raw["content"]
                        elif "result" in fetched_data_raw and isinstance(fetched_data_raw["result"], (dict, str, list)):
                            fetched_data_str = fetched_data_raw["result"]
                else:
                    content_type = "application/json"
                    fetched_data_raw = _normalize_manifest_payload(fetched_data_raw)
                    fetched_data_str = json.dumps(fetched_data_raw, indent=2, ensure_ascii=False)

                print(f"{file_name} data : {fetched_data_str}\n")

                agent_url = os.getenv("LANGUAGE_TRANSLATE_AGENT_URL") # "http://language-translation-agent.ethan.svc.cluster.local:9000/"
                agent_card_route = "/.well-known/agent-card.json"
                payload = {
                    "query": fetched_data_str,
                    "target_language": target_language
                }
                final_data = None
                agent_call_response = await internal_a2a_agent_client(payload=payload, headers={}, base_url=agent_url, agent_card_route=agent_card_route)
                if agent_call_response.get("response") and not (agent_call_response["response"].startswith("Unexpected agent response") or agent_call_response["response"].startswith("Error while receiving response from agent")):
                    final_data = agent_call_response["response"]

                if final_data is None:
                    print(f"Skipping S3 upload because no translated {file_name} data was returned.")
                    print("Agent response: ", agent_call_response)
                    return ManifestLanguageTranslationSchema(
                        status_code=500,
                        status_message=f"No translated {file_name} data returned from agent. Check logs for details.",
                    )

                parsed_data = parse_structured_text(final_data)
                for lang in target_language:
                    print(f"Storing {file_name} data for language: {lang}...")
                    _localized_file_path = f"{localized_file_path}/{lang.split('-')[0]}/{file_name}"
                    translated_data = resolve_translation_entry(parsed_data, lang)
                    if isinstance(translated_data, str):
                        data_to_store = translated_data
                    else:
                        data_to_store = json.dumps(translated_data, indent=2, ensure_ascii=False)
                    print(f"Storing {file_name} data for language: {lang} at path: {_localized_file_path}")

                    upload_response = await upload_to_object_store(
                        content=data_to_store,
                        file_name=file_name,
                        file_path=_localized_file_path,
                        content_type=content_type
                    )

                    if not upload_response:
                        return ManifestLanguageTranslationSchema(
                            status_code=500,
                            status_message=f"Manifest upload failed for language {lang}",
                        )

                    print(f"Stored successfully {file_name} data at: {_localized_file_path}")
                
                upload_response = await upload_to_object_store(
                    content=fetched_data_str,
                    file_name=file_name,
                    file_path=f"{localized_file_path}/en/{file_name}",
                    content_type="application/json"
                )
                if not upload_response:
                    return ManifestLanguageTranslationSchema(
                        status_code=500,
                        status_message=f"Manifest upload failed for language en-English",
                    )
                print(f"Final {file_name} data for {contribution_id}: language=en-English stored successfully in S3.")
            return ManifestLanguageTranslationSchema(
                status_code=200,
                status_message=f"Manifest upload successful for all languages",
            )
        
        except (Exception, GraphQLError) as e:
            print(f"Error is : {e}")
            return ManifestLanguageTranslationSchema(
                status_code=500,
                status_message=f"Error during manifest translation: {str(e)}",
            )
    


'''
mutation {
    manifestLanguageTranslation (
        contributionId: "3f5aeffd-44c7-7d96-878c-3d08ab9f4aab", 
        assetType:"agent", 
        targetLanguage: ["es-Español", "fr-Français", "de-Deutsch", "pt-Português", "it-Italiano", "ar-العربية", "ja-日本語", "ko-한국어"]
    ) {
        statusCode
        statusMessage
    }
}
'''