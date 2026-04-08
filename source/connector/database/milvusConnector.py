from pymilvus import connections
import os

MILVUS_HOST = os.getenv("MILVUS_HOST")
MILVUS_PORT = os.getenv("MILVUS_PORT")
MILVUS_USER = os.getenv("MILVUS_USER")
MILVUS_PASSWORD = os.getenv("MILVUS_PASSWORD")


def connect_to_milvus() -> bool:
    """
    Connect to Milvus server.
    """
    try:
        if "default" in connections.list_connections():
            return True

        connections.connect(
            alias="default",
            host=MILVUS_HOST,
            port=MILVUS_PORT,
            user=MILVUS_USER,
            password=MILVUS_PASSWORD
        )
        return True
    except Exception as e:
        print(f"Milvus Connection failed: {e}")
        return False