import asyncio
import os
import json
from langchain_mcp_adapters.client import MultiServerMCPClient
from typing import List as PyList, Dict, Any
from schemas.graphql.validateSCMSchema import FetchToolsOutputSchema, ValidationDetailsSchema, ToolValidationStatusSchema
from services.auth.check_kcrole_settings import check_roles_fetch_tools
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER

class GitHubMCPConnector:
    
    def __init__(self, url: str, token: str, organization: str, scmType: str, enterpriseId:str):
        self.url = url
        self.token = token
        self.organization = organization
        self.scmType = scmType
        self.enterpriseId = enterpriseId

    async def get_tools(self) -> Dict[str, Any]:

        mcp_servers = {
            "SCM_MCP": {
                "url": os.getenv("SCM_MCP_URL"),
                "transport": "streamable_http"
            }
        }

        client = MultiServerMCPClient(mcp_servers)
        tools_list = await client.get_tools()
        tools = {tool.name: tool for tool in tools_list}

        validations = []
        all_success = True

        async def run_tool(tool_name: str, tool, payload: Dict[str, Any]):
            nonlocal all_success
            try:
                response = await tool.ainvoke(payload)
                if(json.loads(response[0]['text'])['status'] == "error"):
                    all_success = False
                    
                validations.append({
                    "tool_name": tool_name,
                    "status": json.loads(response[0]['text'])['status'],
                    "message": json.loads(response[0]['text'])['message']
                })
            except Exception as e:
                all_success = False
                validations.append({
                    "tool_name": tool_name,
                    "status": "failed",
                    "message": str(e)
                })

        await run_tool(
            "test_scm_org_connection",
            tools["test_scm_org_connection"],
            {
                "scm_type": self.scmType,
                "org_name": self.organization,
                "token": self.token,
                "base_url": self.url
            }
        )

        await run_tool(
            "provision_repo_with_collaborator",
            tools["provision_repo_with_collaborator"],
            {
                "scm_type": self.scmType,
                "org_name": self.organization,
                "repo_name": "myRepo1",
                "admin_token": self.token,
                "collaborator_username": self.enterpriseId,
                "visibility": "private",
                "description": "Repo provisioned via MCP",
                "base_url": self.url
            }
        )

        await run_tool(
            "download_repo_zip",
            tools["download_repo_zip"],
            {
                "scm_type": self.scmType,
                "repo": f"{self.organization}/myRepo1",
                "branch": "main",
                "token": self.token,
                "base_url": self.url
            }
        )

        await run_tool(
            "deprovision_repo_and_revoke_access",
            tools["deprovision_repo_and_revoke_access"],
            {
                "scm_type": self.scmType,
                "org_name": self.organization,
                "repo_name": "myRepo1",
                "admin_token": self.token,
                "collaborator_username": self.enterpriseId,
                "base_url": self.url
            }
        )

        return {
            "overall_status": "success" if all_success else "failed",
            "validations": validations
        }

@check_roles_fetch_tools(FetchToolsOutputSchema, ADMIN, CONTRIBUTOR, REVIEWER)
async def validateSCM(root, info, url, token, organization, scmType, enterpriseId):

    try:
        mcp_client = GitHubMCPConnector(
            url=url,
            token=token,
            organization=organization,
            scmType=scmType,
            enterpriseId=enterpriseId
        )

        result = await mcp_client.get_tools()

        return FetchToolsOutputSchema(
            status="success" if result["overall_status"] == "success" else "failed",
            status_code=200 if result["overall_status"] == "success" else 500,
            details=ValidationDetailsSchema(
                overall_status=result["overall_status"],
                validations=[
                    ToolValidationStatusSchema(
                        tool_name=v["tool_name"],
                        status=v["status"],
                        message=v["message"]
                    )
                    for v in result["validations"]
                ]
            )
        )

    except Exception as e:
        return FetchToolsOutputSchema(
            status="failed",
            status_code=500,
            details=ValidationDetailsSchema(
                overall_status="failed",
                validations=[
                    ToolValidationStatusSchema(
                        tool_name="internal_error",
                        status="failed",
                        message=str(e)
                    )
                ]
            )
        )
