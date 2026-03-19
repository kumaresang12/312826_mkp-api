import graphene

class StatusCountModel(graphene.ObjectType):
    status = graphene.String()
    count = graphene.Int()

class DepartmentContributionModel(graphene.ObjectType):
    department_id = graphene.Int()
    department_name = graphene.String()
    total_count = graphene.Int()
    statuses = graphene.List(StatusCountModel)

class FetchContributionByDepartmentOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(DepartmentContributionModel)