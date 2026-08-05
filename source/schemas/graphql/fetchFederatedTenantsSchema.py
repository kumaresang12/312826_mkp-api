from graphene import ObjectType,Int,String,Boolean,List, DateTime

class FederatedTenant(ObjectType):
    federated_tenant_id = Int()
    federated_tenant_name = String()
    description = String()
    is_active = Boolean()
    created_at = DateTime()
    updated_at = DateTime()
    mcp_endpoint = String()
    asset_count = Int()

class FetchFederatedTenantsOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(FederatedTenant)

