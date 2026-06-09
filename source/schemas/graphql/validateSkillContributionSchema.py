import graphene


class SkillValidationViolation(graphene.ObjectType):
    section = graphene.String()
    line = graphene.Int()
    message = graphene.String()


class ValidateSkillContributionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    result = graphene.String()
    skill_id = graphene.Int()
    violations = graphene.List(SkillValidationViolation)
    manifest = graphene.JSONString()
