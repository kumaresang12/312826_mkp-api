import graphene


class DepartmentCatalogType(graphene.ObjectType):
    catalog_id = graphene.Int()
    catalog_name = graphene.String()
    catalog_description = graphene.String()
    is_active = graphene.Boolean()


class DepartmentType(graphene.ObjectType):
    department_id = graphene.Int()
    department_name = graphene.String()
    catalogs = graphene.List(DepartmentCatalogType)


class FetchDepartmentCatalogResponseType(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.Field(DepartmentType)
