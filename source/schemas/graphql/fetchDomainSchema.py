from graphene import Int, String, Boolean, List, ObjectType

class DomainModel(ObjectType):
    domain_id = Int()
    domain_name = String()
    description = String()
    is_active = Boolean()


class DomainOutputSchema(ObjectType):
    status_code = Int()
    status_message = String()
    data = List(DomainModel)
