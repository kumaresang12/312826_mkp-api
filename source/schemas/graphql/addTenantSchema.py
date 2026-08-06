from graphene import String, ObjectType, Int, Field

class TenantDetails(ObjectType):
    federated_tenant_id = Int()
    federated_tenant_name = String()
    mcp_endpoint = String()

class AddTenantOutput(ObjectType):
    status_code = String()
    status_message = String()
    data = Field(TenantDetails)

 