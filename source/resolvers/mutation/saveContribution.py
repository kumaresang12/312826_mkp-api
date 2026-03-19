from uuid import uuid4
from graphene import Mutation, String, Int, Float, NonNull, List, Boolean, JSONString
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.saveContributionSchema import SaveContributionOutputSchema
from services.contributeService import create_agent, upload_to_object_store
from services.fetchSCMConfigService import fetch_scm_config
from services.mcpService import create_repo

import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

static_manifest = [
  {
    "stepName": "Outage Detection & Response Agent",
    "description": "Automatically detect, classify, and prioritize outages using smart meter data and weather feeds.",
    "department": "Grid Operations",
    "category": "function",
    "categoryValue": "Grid Operations",
    "about": "Outage Detection & Response Agent is an enterprise-grade AI agent designed for Grid Operations control rooms and distribution operations teams. It leverages advanced analytics and machine learning models trained on historical outage events to detect, classify, and prioritize outage signals in real time. By correlating SCADA alarms, OMS events, and weather feeds, the agent identifies likely outage clusters and recommends restoration priorities based on safety risk, customer impact, and critical infrastructure proximity.\n\nThe agent supports both synchronous operator alerts and asynchronous workflow automation, triggering downstream processes such as crew dispatch notifications and escalation workflows. It applies configurable thresholds aligned with operational policies and regulatory expectations. All detections, classifications, and recommended actions are fully trace-logged to ensure audit readiness and compliance with reliability standards. Designed for high-availability environments, the agent improves situational awareness while reducing manual triage during high-volume events.",
    "capabilities": [
      "IT Verified",
      "NERC Compliant",
      "Audit Enabled"
    ],
    "useCases": [
      {
        "title": "Real-Time Outage Signal Detection",
        "description": "Identifies outage patterns from SCADA and OMS signals with confidence scoring and prioritization."
      },
      {
        "title": "Event Classification & Prioritization",
        "description": "Ranks events based on safety impact, customer count, feeder criticality, and weather severity."
      },
      {
        "title": "Automated Escalation Triggers",
        "description": "Initiates configurable alerts and downstream workflows for high-risk or large-scale outages."
      },
      {
        "title": "Storm Correlation Analysis",
        "description": "Correlates weather severity data with outage clusters to anticipate restoration complexity."
      },
      {
        "title": "Operator Situation Summaries",
        "description": "Generates concise shift-ready summaries of active outages, risks, and recommended actions."
      },
      {
        "title": "Post-Event Review Support",
        "description": "Creates structured timelines and contributing-factor analysis for reliability improvement reviews."
      }
    ],
    "performanceStats": [
      {
        "label": "Accuracy",
        "value": "98.6%"
      },
      {
        "label": "Speed",
        "value": "1.7s"
      },
      {
        "label": "Reliability",
        "value": "98.4%"
      }
    ],
    "integrations": [
      "SCADA",
      "OMS",
      "Weather API"
    ],
    "provider": "Google",
    "model": "Gemini",
    "tag": [
      "scada",
      "oms",
      "weather"
    ],
    "status": "installed",
    "cost": "$38 per month",
    "Inputs": [
      {
        "title": "Department",
        "description": "Target department or business unit",
        "options": [
          "Grid Operations",
          "Enterprise-wide"
        ]
      },
      {
        "title": "Data Source",
        "description": "Primary data integration",
        "options": [
          "SCADA",
          "OMS",
          "Weather API"
        ]
      }
    ],
    "Outputs": [
      {
        "title": "Analytics Report",
        "description": "Generated insights and recommendations",
        "options": [
          "Grid Operations performance improved by 21%"
        ]
      },
      {
        "title": "Action Items",
        "description": "Automated next steps",
        "options": [
          "23,500 actions processed this quarter"
        ]
      }
    ],
    "rating": "4.9/5.0",
    "totalRuns": 21400,
    "currentVersion": "v1.1.0",
    "lastUpdated": "11-Mar-26",
    "owner": "AI Platform Team",
    "pricingModel": "Usage-Based",
    "basePrice": "$0",
    "perRun": "$0.12",
    "estimatedMonthlyCost": "$1,248",
    "enterpriseTier": [
      "Unlimited users",
      "Audit logging",
      "24/7 support",
      "SLA 99.9%"
    ],
    "costBreakdown": {
      "compute": "44%",
      "apiCalls": "27%",
      "storage": "14%",
      "support": "15%"
    },
    "roi_&_value": {
      "monthlySavings": "$24,800",
      "hoursSavedPerMonth": "1,460",
      "errorReduction": "78%",
      "paybackPeriod": "1 month",
      "adoptionRate": "61%",
      "satisfaction": "4.9/5.0",
      "roiImpactSummary": "Based on 21,400 runs to date, Outage Communication Bot has reduced manual effort by 1,460 hours per month. The 78% error reduction rate has improved proactive communication effectiveness across the Customer Service department. With a payback period of 1 month, this agent delivers strong ROI for PPL Electric Utilities."
    },
    "compliance": {
      "a2a_protocol_compliance": {
        "status": "passed",
        "version": "v2.1",
        "last_audit": "2026-02-25"
      },
      "mcp_compliance": {
        "status": "passed",
        "version": "CIP-013-2",
        "last_audit": "2026-02-20"
      },
      "responsible_ai": {
        "status": "passed",
        "version": "2024 Rev",
        "last_audit": "2026-02-18"
      },
      "code_validation": {
        "status": "passed",
        "version": "2024 Rev",
        "last_audit": "2026-02-18"
      }
    }
  }
]

class SaveContributionMutation(Mutation):
    class Arguments:
        agent_type = NonNull(String)
        name = NonNull(String)
        description = String()
        audience = List(String)
        version = String()
        department_id = Int()
        domain_ids = List(Int)
        capabilities = List(String)
        a2a_compliant = Boolean()
        mcp_compliant = Boolean()
        time_saved_per_exec = Float()
        cost_per_exec = Float()
        est_roi = Float()
        est_time_per_month = Float()
        est_net_val_per_month = Float()
        created_by = NonNull(String)
        catalog_id = Int()
        catalog_data_id = Int()
        manifest = NonNull(JSONString)

    Output = SaveContributionOutputSchema

    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            scm_details = await fetch_scm_config()
            scm = scm_details[0]

            base_url = scm.repo_url
            organization = scm.organization
            token_name = scm.token_name

            MCP_SERVERS = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http"
                }
            }

            scm_type = {
                "GitHub Enterprise": "github",
                "GitLab": "gitlab",
            }.get(scm.scm_name)

            repo_details = await create_repo(
                base_url=base_url,
                org_name=organization,
                repo_name=kwargs["name"],
                admin_token=token_name.strip(),
                collaborator_username=kwargs["created_by"],
                visibility="private",
                description="Initial commit",
                mcp_servers=MCP_SERVERS,
                scm_type=scm_type
            )

            if not repo_details or repo_details.get("status") == "error" or not repo_details.get("data") or not repo_details["data"].get("repo"):
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=repo_details.get("message", "Repository creation failed") if repo_details else "Repository creation failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )

            # contribution_id = repo_details["repo_id"]
            contribution_id = uuid4()

            data = {
                **kwargs,
                "contribution_id": contribution_id,
                "repo_url": repo_details["data"]["repo"]["url"],
                "branch": repo_details["data"]["repo"]["feature_branch"]
            }

            created, agent_id, reason = await create_agent(
                db_pool=db_pool,
                **data
            )

            if not created or not agent_id:
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details=reason or "Contribution submission failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )
            
            manifest = kwargs.get("manifest", {})
            manifest["source"] = {
                "repo_url": repo_details["data"]["repo"]["url"],
                "branch": repo_details["data"]["repo"]["feature_branch"]
            }
            manifest["static_manifest"] = static_manifest

            tool_response =  await upload_to_object_store(
                content=manifest, 
                file_name="manifest.json", 
                file_path= f"contribution/agent/{contribution_id}/manifest/manifest.json"
            )

            if not tool_response:
                return SaveContributionOutputSchema(
                    status_code=500,
                    status_message="Failed",
                    status_details="Manifest upload failed",
                    contribution_id=None,
                    agent_id=None,
                    repo_url=None,
                    branch=None,
                    final_manifest=None
                )

            return SaveContributionOutputSchema(
                status_code=200,
                status_message="Success",
                status_details=f"Contribution submitted successfully",
                contribution_id=str(contribution_id),
                agent_id=agent_id,
                repo_url=repo_details["data"]["repo"]["url"],
                branch=repo_details["data"]["repo"]["feature_branch"],
                final_manifest=manifest
            )

        except Exception as e:
            print(f"Error creating contribution: {str(e)}")
            return SaveContributionOutputSchema(
                status_code=500,
                status_message="Failed",
                status_details=str(e),
                contribution_id=None,
                agent_id=None,
                repo_url=None,
                branch=None,
                final_manifest=None
            )
        

'''
mutation saveContribution {
    saveContribution(
        agentType: "<agent_type>"
        name: "<agent_name>"
        description: "<agent_desc>"
        audience: "<audience>"
        capabilities: ["<cap1>", "<cap2>"]
        departmentId: <dep_id>
        domainIds: [1, 2]
        version: "<version>"
        a2aCompliant: true
        mcpCompliant: false
        timeSavedPerExec: <time_in_min>
        costPerExec: <cost>
        estRoi: <roi>
        estTimePerMonth: <time_in_hour>
        estNetValPerMonth: <cost>
        createdBy: "<user>"
        catalogId: <catalog_id>
        catalogDataId: <catalog_data_id>
        manifest: "<manifest json>"
    ) {
        statusCode
        statusMessage
        statusDetails
        contributionId
        agentId
        repoUrl
        branch
        finalManifest
    }
}
'''