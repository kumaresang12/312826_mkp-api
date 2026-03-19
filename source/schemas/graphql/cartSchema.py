from graphene import ObjectType,Int,String,Boolean,List,Union,Field

class AddCartOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()

class CartData(ObjectType):
    order_id = String()
    name = String()
    agent_id = Int()
    asset_id = String()
    description = String()
    agent_type = String()
    contribution_id = String()
    audience  = List(String)
    version = String()
    capabilities = List(String)
    repo_url = String()
    ecr_url = String()
    branch = String()
    agent_endpoint = String()
    validation_status = String()
    is_publish = Boolean()
    is_active = Boolean()
    a2a_compliant = Boolean()
    mcp_compliant = Boolean()
    time_saved_per_exec = String()
    cost_per_exec = String()
    est_roi = String()
    est_time_per_month = String()
    est_net_val_per_month = String()
    created_by = String()
    created_at = String()
    updated_at = String()
    prices = String()
    department_name = String()
    validators_list = List(String)

class FetchedData(ObjectType):
    cart_count = Int()
    total_price = Int()
    cart_data = List(CartData)

class MessageObject(ObjectType):
    message = String()

class FetchCartDataUnion(Union):
    class Meta:
        types = (FetchedData, MessageObject)

class FetchCartOutput(ObjectType):
    status_code = Int()
    status_message = String()
    data = Field(FetchCartDataUnion)
    
class RemoveCartInputSchema(ObjectType):
    name = String()
    asset = String()
    status = String()

class RemoveCartOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = String()
