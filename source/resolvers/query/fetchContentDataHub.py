from schemas.graphql.fetchDataHubContentSchema import StoredFileOutputSchema
from services.contributeService import fetch_from_object_store
from services.languageTranslationService import get_agents
import os
from dotenv import load_dotenv
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR

if os.path.exists(".env"):
    load_dotenv()

@require_roles_with_response(StoredFileOutputSchema, ADMIN, CONTRIBUTOR)
async def fetch_stored_file(root, info, **kwargs):
    try:
        file_path = kwargs.get("file_path")
        file_name = kwargs.get("file_name")

        if not file_path or not file_name:
            return StoredFileOutputSchema(
                status_code=400,
                status_message="file_path and file_name are required",
                data=None
            )

        response = await fetch_from_object_store(file_path,file_name)
        content = response.get("content")
        
        lang = kwargs.get("lang", "en-English")
        
        if content:

            top_level_data = [{"name": content.get("name") or "","summary": content.get("summary") or ""}]

            translated_top = await get_agents(top_level_data,lang,["name", "summary"])

            translated_top = translated_top[0] if translated_top else {}

            content["name"] = translated_top.get("name", content.get("name"))
            content["summary"] = translated_top.get("summary", content.get("summary"))

            checks = content.get("checks", [])

            if checks:
                check_name_data = [{"name": c.get("name") or ""} for c in checks]

                translated_check_names = await get_agents(check_name_data,lang,["name"])

                for i, check in enumerate(checks):
                    if i < len(translated_check_names):
                        check["name"] = translated_check_names[i].get(
                            "name", check.get("name")
                        )

                all_issues = []
                issue_map = []

                for check_index, check in enumerate(checks):
                    issues = check.get("details", {}).get("issues", [])
                    for issue_index, issue in enumerate(issues):
                        all_issues.append({"cause": issue.get("cause") or "","origin": issue.get("origin") or "","fix_recommendation": issue.get("fix_recommendation") or ""})
                        issue_map.append((check_index, issue_index))

                if all_issues:
                    translated_issues = await get_agents(all_issues,lang,["cause", "origin", "fix_recommendation"])

                    for i, (check_idx, issue_idx) in enumerate(issue_map):
                        issue = checks[check_idx]["details"]["issues"][issue_idx]
                        translated_issue = translated_issues[i]

                        issue["cause"] = translated_issue.get("cause", issue.get("cause"))
                        issue["origin"] = translated_issue.get("origin", issue.get("origin"))
                        issue["fix_recommendation"] = translated_issue.get("fix_recommendation",issue.get("fix_recommendation"))

                content["checks"] = checks

        translated_data = content

        return StoredFileOutputSchema(
            status_code=response.get("status_code", 200),
            status_message=response.get("message", "Success"),
            data=translated_data
        )

    except Exception as e:
        print(f"ERROR while fetching stored file: {str(e)}")
        return StoredFileOutputSchema(
            status_code=500,
            status_message="Failed to fetch file from datahub",
            data=None
        )


'''
query FetchDataHubFileContent {
    fetchDataHubFileContent(
        filePath: "<file_path>"
        fileName: "<file_name>"
    ) {
        statusCode
        statusMessage
        data
    }
}
'''