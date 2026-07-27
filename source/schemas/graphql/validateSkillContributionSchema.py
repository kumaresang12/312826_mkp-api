import graphene


class SkillValidationViolation(graphene.ObjectType):
    section = graphene.String()
    message = graphene.String()
    translated_section = graphene.String()
    translated_message = graphene.String()


class ValidateSkillContributionOutputSchema(graphene.ObjectType):
    status_code = graphene.Int()
    status_message = graphene.String()
    result = graphene.String()
    skill_id = graphene.Int()
    violations = graphene.List(SkillValidationViolation)
    manifest = graphene.JSONString()
    translated_status_message = graphene.String()
    translated_result = graphene.String()
