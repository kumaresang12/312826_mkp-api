class S3Connector:

    def __init__(self, client, storage_type: str, credentials: str):
        self.client = client
        self.storage_type = storage_type
        self.credentials = credentials

    async def check_connection(self) -> dict:
        try:
            response = await self.client.call_tool(
                "connect_storage",
                {
                    "storage_type": self.storage_type,
                    "credentials": self.credentials,
                }
            )

            structured = getattr(response, "structured_content", {}) or {}
            status_code = structured.get("status_code")
            message = structured.get("message", "")

            if status_code == 200:
                return {
                    "status_code": 200,
                    "status": "SUCCESS",
                    "message": message
                }
            else:
                return {
                    "status_code": status_code or 500,
                    "status": "FAILED",
                    "message": message
                }

        except Exception as e:
            return {
                "status_code": 500,
                "status": "FAILED",
                "message": str(e)
            }