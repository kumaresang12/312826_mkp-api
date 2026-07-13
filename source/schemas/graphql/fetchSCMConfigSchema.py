import graphene

class SCMConfigModel(graphene.ObjectType):
    scm_name = graphene.String()
    repo_url = graphene.String()
    organization = graphene.String()
    token_name = graphene.String()


class fetchSCMConfigOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    data = graphene.List(SCMConfigModel)

