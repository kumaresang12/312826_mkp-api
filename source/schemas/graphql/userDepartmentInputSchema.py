import graphene


class AddDepartmentsToUserInput(graphene.InputObjectType):
    user_id = graphene.Int(required=True)
    department_ids = graphene.List(graphene.Int, required=True)


class RemoveDepartmentsFromUserInput(graphene.InputObjectType):
    user_id = graphene.Int(required=True)
    department_ids = graphene.List(graphene.Int, required=True)
