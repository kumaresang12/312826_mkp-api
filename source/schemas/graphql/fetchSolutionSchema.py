import graphene

class SolutionModel(graphene.ObjectType):
    solution_id = graphene.Int()
    solution_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    image = graphene.String()
    industry_id = graphene.List(graphene.Int)
    reference_table_name = graphene.String()


class SolutionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(SolutionModel)