import graphene


class ComplianceCheckType(graphene.ObjectType):
    compliance_check_id = graphene.Int()
    compliance_check_name = graphene.String()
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
    compliance_check_type = graphene.String()


class ComplianceCheckCreateInput(graphene.InputObjectType):
    compliance_check_name = graphene.String(required=True)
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
    compliance_check_type = graphene.String()


class ComplianceCheckUpdateInput(graphene.InputObjectType):
    compliance_check_name = graphene.String()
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
    compliance_check_type = graphene.String()

class SaveComplianceCheckItemInput(graphene.InputObjectType):
    compliance_check_id = graphene.Int(required=True)
    is_active = graphene.Boolean(required=True)
    is_mandatory = graphene.Boolean(required=True)


class SaveComplianceCheckInput(graphene.InputObjectType):
    checks = graphene.List(SaveComplianceCheckItemInput, required=True)
