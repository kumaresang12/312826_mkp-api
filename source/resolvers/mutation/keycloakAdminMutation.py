import graphene
from graphql import GraphQLError

from connector.database.postgresConnector import get_db_pool
#from services.auth.graphql_auth import graphql_require_role
from services.auth.keycloak_admin_service import (
    create_group,
    add_user_to_group,
    assign_role_to_user,
)
from services.addDepartmentService import create_department


class KeycloakAdminMutation(graphene.ObjectType):

    createGroup = graphene.Field(
        graphene.String,
        groupName=graphene.String(required=True)
    )

    addUserToGroup = graphene.Field(
        graphene.String,
        username=graphene.String(required=True),
        groupName=graphene.String(required=True)
    )

    assignRoleToUser = graphene.Field(
        graphene.String,
        username=graphene.String(required=True),
        roleName=graphene.String(required=True)
    )

    async def resolve_createGroup(self, info, groupName):
       # graphql_require_role(info, ["sreadmin"])

        try:
            #Creating group in Keycloak
            result = create_group(groupName)

            #Insert into department table
            pool = await get_db_pool()
            dept_status = await create_department(pool, groupName)

            if dept_status == "error":
                raise Exception("Department creation failed")

            if dept_status == "exists":
                return result.get(
                    "message",
                    "Group created successfully (department already exists)"
                )

            return result.get(
                "message",
                "Group and department created successfully"
            )

        except Exception as e:
            raise GraphQLError(f"Create group failed: {str(e)}")

    def resolve_addUserToGroup(self, info, username, groupName):
        #graphql_require_role(info, ["sreadmin"])

        try:
            result = add_user_to_group(username, groupName)
            return result.get("message", "User added to group successfully")
        except Exception as e:
            raise GraphQLError(f"Add user to group failed: {str(e)}")

    def resolve_assignRoleToUser(self, info, username, roleName):
        #graphql_require_role(info, ["sreadmin"])

        try:
            result = assign_role_to_user(username, roleName)
            return result.get("message", "Role assigned to user successfully")
        except Exception as e:
            raise GraphQLError(f"Assign role failed: {str(e)}")
