import graphene

class ManifestLanguageTranslationSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()