from graphene import String, ObjectType, Int

class TenantDetails(ObjectType):
    federated_tenant_id = Int()
    federated_tenant_name = String()
    mcp_endpoint = String()

class AddTenantOutput(ObjectType):
    status_code = String()
    status_message = String()
    data = TenantDetails()

 