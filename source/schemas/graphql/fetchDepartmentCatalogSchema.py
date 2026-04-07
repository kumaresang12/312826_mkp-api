import graphene


class DepartmentCatalogItemType(graphene.ObjectType):
    catalog_data_id = graphene.Int()
    catalog_data_name = graphene.String()
    is_active = graphene.Boolean()
    icon = graphene.String()


class DepartmentCatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    is_active = graphene.Boolean()
    catalog_items = graphene.List(DepartmentCatalogItemType)


class DepartmentType(graphene.ObjectType):
    department_id = graphene.Int()
    department_name = graphene.String()
    catalogs = graphene.List(DepartmentCatalogType)


class FetchDepartmentCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(DepartmentType)
