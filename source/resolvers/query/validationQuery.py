import graphene
from connector.database.postgresConnector import get_db_pool
import services.validationServicegraphql as service
from schemas.graphql.validationTypeSchema import ValidationListResponseType
from services.languageTranslationService import get_agents
from services.auth.contribution_authorization import require_roles_with_response
from services.auth.contibution_roles import ADMIN,CONTRIBUTOR,USER,REVIEWER
class ValidationQuery(graphene.ObjectType):

    fetch_validations_by_department = graphene.Field(
        ValidationListResponseType,
        department_id=graphene.Int(required=True),
        lang=graphene.String()
    )

    @require_roles_with_response(ValidationListResponseType, ADMIN, CONTRIBUTOR, REVIEWER)
    async def resolve_fetch_validations_by_department(self, info, department_id, lang="en-English"):
        pool = await get_db_pool()
        data = await service.get_validations_by_department(pool, department_id)
        translating_fields = ["validation_name", "description", "audience", "asset_type", "severity"]
        translated_data = await get_agents(data, lang, translating_fields)
        return ValidationListResponseType(
            status_code=200,
            status_message="Success",
            data=translated_data
        )

    fetch_active_validations = graphene.Field(
        ValidationListResponseType,
        department_id=graphene.Int(required=True),
        asset_type=graphene.String(required=True),
        contribution_type=graphene.String(required=True),
        lang=graphene.String()
    )
    
    @require_roles_with_response(ValidationListResponseType, ADMIN,CONTRIBUTOR,REVIEWER )
    async def resolve_fetch_active_validations(
        self, info, department_id, asset_type, contribution_type,lang="en-English"
    ):
        pool = await get_db_pool()
        data = await service.get_validations_by_department_asset_contribution(
            pool, department_id, asset_type, contribution_type
        )

        translating_fields = ["validation_name", "description"]
        translated_data = await get_agents(data, lang, translating_fields)
        return ValidationListResponseType(
            status_code=200,
            status_message="Success",
            data=translated_data
        )
