import graphene

class DeptDetailsOutputSchema(graphene.ObjectType):
    department_id= graphene.ID()
    department_name=graphene.String()
    description=graphene.String()
    is_active=graphene.Boolean()
    
class BaseResponseModel(graphene.ObjectType):
    status = graphene.Int()
    status_message = graphene.String()

class DeptDetails(BaseResponseModel):
    data=graphene.Field(DeptDetailsOutputSchema)

