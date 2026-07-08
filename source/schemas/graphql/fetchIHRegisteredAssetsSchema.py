import graphene


class IHRegisteredAssetItem(graphene.ObjectType):
    asset_id              = graphene.String()
    name                  = graphene.String()
    asset_type            = graphene.String()   # "Agent" | "MCP" | "Skill"
    ih_installed_by       = graphene.String()   # enterprise ID / username
    ih_installed_at       = graphene.String()   # ISO timestamp
    ih_installed_version  = graphene.String()   # version at install time
    current_version       = graphene.String()   # latest version from asset table
    is_ih_active          = graphene.Boolean()  # active/inactive toggle state
    is_ih_registered      = graphene.Boolean()  # current registration state in asset table
    uninstalled_at        = graphene.String()   # ISO timestamp of soft-delete
    uninstalled_by        = graphene.String()   # user who triggered the delete
    contribution_id       = graphene.String()   # contribution UUID from ih_payload


class FetchIHRegisteredAssetsOutputSchema(graphene.ObjectType):
    status_code    = graphene.Int()
    status_message = graphene.String()
    data           = graphene.List(IHRegisteredAssetItem)
