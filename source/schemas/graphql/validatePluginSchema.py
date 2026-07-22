import graphene


class PluginValidationItem(graphene.ObjectType):
    section = graphene.String()
    status = graphene.String()
    message = graphene.String()


class PluginComponentItem(graphene.ObjectType):
    component = graphene.String()
    items = graphene.List(graphene.String)


class ValidatePluginOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    result = graphene.String()
    provider = graphene.String()
    provider_compatible = graphene.Boolean()
    components = graphene.List(PluginComponentItem)
    failures = graphene.List(PluginValidationItem)
    warnings = graphene.List(PluginValidationItem)
    validation_report = graphene.JSONString()
    manifest = graphene.JSONString()
