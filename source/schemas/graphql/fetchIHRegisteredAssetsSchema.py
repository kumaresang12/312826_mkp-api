import graphene


class IHRegisteredAssetItem(graphene.ObjectType):
    asset_id       = graphene.String()
    name           = graphene.String()
    asset_type     = graphene.String()   # "Agent" | "MCP" | "Skill"
    ih_agent_id    = graphene.String()   # IH-assigned UUID
    ih_installed_by = graphene.String()  # enterprise ID / username
    ih_installed_at = graphene.String()  # ISO timestamp
    is_ih_active   = graphene.Boolean()


class FetchIHRegisteredAssetsOutputSchema(graphene.ObjectType):
    status_code    = graphene.Int()
    status_message = graphene.String()
    data           = graphene.List(IHRegisteredAssetItem)
