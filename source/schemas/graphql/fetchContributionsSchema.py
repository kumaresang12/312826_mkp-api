import graphene
from graphene.types.datetime import DateTime

class ValidationItemModel(graphene.ObjectType):
    id = graphene.Int()
    validator_id = graphene.Int()
    validator_name = graphene.String()
    validator_status = graphene.String()

class ContributionItemModel(graphene.ObjectType):
    agent_id = graphene.Int()
    name = graphene.String()
    agent_type = graphene.String()
    version = graphene.String()
    contribution_id = graphene.UUID()
    contribution_status = graphene.String()
    branch = graphene.String()
    merge_ref = graphene.String()
    duration = graphene.String()
    created_by = graphene. String()
    department_name = graphene.String()
    deployed = graphene.Boolean()
    runtime = graphene.String()
    enabled_for_user = graphene.Boolean()
    repo_url = graphene.String()
    a2a_compliant = graphene.String()
    mcp_compliant = graphene.String()
    data = graphene.List(ValidationItemModel)

class FetchContributionsOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(ContributionItemModel)