from graphene import Int, String, Boolean, List, ObjectType

class DepartmentModel(ObjectType):
    department_id = Int()
    department_name = String()
    description = String()
    is_active = Boolean()
    display_name = String()


class DepartmentOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(DepartmentModel)