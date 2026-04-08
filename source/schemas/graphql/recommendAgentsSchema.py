from graphene import ObjectType,Int,String,Boolean,List,Float,Field
from graphene.types.generic import GenericScalar
from graphene.types.datetime import DateTime
from resolvers.query.fetchAgentValidationStatus import fetch_agent_validation_status

class Validation(ObjectType):
    validationStages = GenericScalar()

class RecommendAgent(ObjectType):
    asset_id = String()
    agent_type = String()
    contribution_id = String()
    name = String()
    description = String()
    audience = List(String)
    version = String()
    capabilities = List(String)
    domain_ids = List(Int)
    department_id = Int() 
    repo_url = String()
    ecr_url = String()
    branch = String()
    agent_endpoint = String()  
    validation_status = String()
    is_publish = Boolean()
    is_active = Boolean()
    a2a_compliant = Boolean()
    mcp_compliant = Boolean()
    time_saved_per_exec = Float()
    cost_per_exec = Float()
    est_roi = Float()
    est_time_per_month = Float()
    est_net_val_per_month = Float()
    created_by = String()
    created_at = DateTime()
    updated_at = DateTime()
    validations = Field(Validation, resolver=fetch_agent_validation_status)
    final_score = Float()  # Add final_score field to hold the computed score for recommendations

class RecommendAgentsOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(GenericScalar)
