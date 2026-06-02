import graphene


class DepartmentCatalogDataToggleInput(graphene.InputObjectType):
    catalog_id = graphene.Int(required=True)
    catalog_data_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class UpdateDepartmentCatalogInput(graphene.InputObjectType):
    department_id = graphene.Int(required=True)
    catalog_items = graphene.List(DepartmentCatalogDataToggleInput)


class UpdateDepartmentCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
