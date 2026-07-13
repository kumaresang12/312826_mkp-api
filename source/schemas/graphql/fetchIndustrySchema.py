import graphene

class IndustryModel(graphene.ObjectType):
    industry_id = graphene.Int()
    industry_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    image = graphene.String()
    industry_category_id = graphene.Int()

class IndustryOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(IndustryModel)
