import graphene

class RepoDownloadOutput(graphene.ObjectType):
    success = graphene.Boolean()
    file_content = graphene.String()
    filename = graphene.String()
    error = graphene.String()