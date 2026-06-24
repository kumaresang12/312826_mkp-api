import graphene

class DeptDetailsInputSchema(graphene.InputObjectType):
    department_name= graphene.String(required=True)

