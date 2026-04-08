
import asyncpg
from typing import List, Union
from pydantic import BaseModel
import os
from dotenv import load_dotenv

if(os.path.exists(".env")):
    load_dotenv()

class DBConnectionError(BaseModel):
    error: str

async def get_db_pool() -> Union[asyncpg.Pool, DBConnectionError]:
    if not hasattr(get_db_pool, "pool"):
        try:
            get_db_pool.pool = await asyncpg.create_pool(
                user=os.getenv('PGSQL_USER'),  
                password=os.getenv('PGSQL_PASS'),
                database=os.getenv('PGSQL_DBNAME'),
                host=os.getenv('PGSQL_HOST'),
                port=int(os.getenv('PGSQL_PORT',"5432")),
                min_size=1,
                max_size=10,
            )
        except Exception as e:
            return DBConnectionError(error=f"Unable to connect to database: {e}")
    return get_db_pool.pool