import graphene


class NavigationPaneType(graphene.ObjectType):
    navigation_pane_id = graphene.Int()
    navigation_pane_name = graphene.String()
    navigation_pane_description = graphene.String()
    is_active = graphene.Boolean()


class NavigationPaneCreateInput(graphene.InputObjectType):
    navigation_pane_name = graphene.String(required=True)
    navigation_pane_description = graphene.String()
    is_active = graphene.Boolean()


class NavigationPaneUpdateInput(graphene.InputObjectType):
    navigation_pane_name = graphene.String()
    navigation_pane_description = graphene.String()
    is_active = graphene.Boolean()


class SaveNavigationPaneItemInput(graphene.InputObjectType):
    navigation_pane_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)


class SaveNavigationPaneConfigInput(graphene.InputObjectType):
    panes = graphene.List(SaveNavigationPaneItemInput, required=True)
