import graphene


class DepartmentCatalogToggleInput(graphene.InputObjectType):
    catalog_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class UpdateDepartmentCatalogInput(graphene.InputObjectType):
    department_id = graphene.Int(required=True)
    catalogs = graphene.List(DepartmentCatalogToggleInput)


class UpdateDepartmentCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
