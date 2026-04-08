import graphene

class EcosystemPartnerModel(graphene.ObjectType):
    ecosystem_partner_id = graphene.Int()
    ecosystem_partner_name = graphene.String()
    description = graphene.String()
    is_active = graphene.Boolean()
    image = graphene.String()

class EcosystemOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(EcosystemPartnerModel)
