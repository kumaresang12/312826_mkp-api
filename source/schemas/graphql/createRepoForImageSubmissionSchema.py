import graphene

class CreateRepoForImageSubmissionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    status_details = graphene.String()
    repo_url = graphene.String()
    branch = graphene.String()
