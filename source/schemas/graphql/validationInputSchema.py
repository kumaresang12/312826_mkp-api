import graphene


class ValidationType(graphene.ObjectType):

    validation_id = graphene.Int()
    department_id = graphene.Int()

    validation_name = graphene.String()
    description = graphene.String()
    fix_suggestion = graphene.String()
    category = graphene.String()

    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()

    url = graphene.String()

    audience = graphene.List(graphene.String)
    asset_type = graphene.List(graphene.String)

    severity = graphene.String()
    contribution_type = graphene.List(graphene.String)

    validation_type = graphene.String()


class ValidationCreateInput(graphene.InputObjectType):

    department_id = graphene.Int(required=True)

    validation_name = graphene.String(required=True)
    description = graphene.String()
    fix_suggestion = graphene.String()
    category = graphene.String()

    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()

    url = graphene.String()

    audience = graphene.List(graphene.String, required=True)
    asset_type = graphene.List(graphene.String, required=True)

    severity = graphene.String(required=True)
    contribution_type = graphene.List(graphene.String, required=True)

    validation_type = graphene.String()


class ValidationUpdateInput(graphene.InputObjectType):

    validation_name = graphene.String()
    description = graphene.String()
    fix_suggestion = graphene.String()
    category = graphene.String()

    is_active = graphene.Boolean()
    is_mandatory = graphene.Boolean()

    url = graphene.String()

    audience = graphene.List(graphene.String)
    asset_type = graphene.List(graphene.String)

    severity = graphene.String()
    contribution_type = graphene.List(graphene.String)

    validation_type = graphene.String()


class SaveValidationItemInput(graphene.InputObjectType):

    validation_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)
    is_mandatory = graphene.Boolean(required=True)


class SaveValidationInput(graphene.InputObjectType):

    department_id = graphene.Int(required=True)
    checks = graphene.List(SaveValidationItemInput, required=True)