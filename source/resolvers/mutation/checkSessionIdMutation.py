from datetime import datetime,timedelta
import uuid6
from graphene import Mutation, String
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from schemas.graphql.checkSessionIdSchema import CheckSessionIdOutputSchema, SessionIdDetails

class CheckSessionIdMutation(Mutation):
    class Arguments:
        username = String(required=True)
        asset_id = String(required=True)
        agent_name = String(required=True)
    
    Output = CheckSessionIdOutputSchema
    
    async def mutate(self, info, **kwargs):
        try:
            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))
            async with db_pool.acquire() as conn:
                exists = await conn.fetchrow(
                    """
                    SELECT session_id,created_at
                    FROM neump.session_management
                    WHERE user_name = $1 AND asset_id = $2 
                    """,
                    kwargs['username'],
                    kwargs['asset_id'],
                )
                
                if exists and (exists['created_at'] is not None) and (exists['created_at'] > (datetime.now() - timedelta(hours=8))):
                    return CheckSessionIdOutputSchema(status_code = 200, status_message="success", data=SessionIdDetails(session_id=exists['session_id'], is_new=False))
                elif exists and (exists['created_at'] is not None) and (exists['created_at'] <= (datetime.now() - timedelta(hours=8))):
                    new_session_id = str(uuid6.uuid7().hex)
                    await conn.execute(
                        """
                        UPDATE neump.session_management 
                        SET session_id = $1, created_at = now()
                        WHERE user_name = $2 AND asset_id = $3
                        """,
                        new_session_id,
                        kwargs['username'],
                        kwargs['asset_id']
                    )
                    return CheckSessionIdOutputSchema(status_code = 200, status_message="success", data=SessionIdDetails(session_id=new_session_id, is_new=True))
                else:
                    new_session_id = str(uuid6.uuid7().hex)
                    await conn.execute(
                        """
                        INSERT INTO neump.session_management (user_name, session_id, asset_id, agent_name, created_at)
                        VALUES ($1, $2, $3, $4, now())
                        """,
                        kwargs['username'],
                        new_session_id,
                        kwargs['asset_id'],
                        kwargs['agent_name']
                    )
                    return CheckSessionIdOutputSchema(status_code = 200, status_message="success", data=SessionIdDetails(session_id=new_session_id, is_new=True))
        except Exception as e:
            print(f"error: {str(e)}") 
            return CheckSessionIdOutputSchema(status_code = 500, status_message = "failed", data=SessionIdDetails(session_id=None, is_new=False))
                        

