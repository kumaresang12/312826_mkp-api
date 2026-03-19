# services/authService.py

import requests
from config.config import KEYCLOAK_BASE_URL, KEYCLOAK_REALM, KEYCLOAK_CLIENT_ID, KEYCLOAK_CLIENT_SECRET

class AuthService:

    @staticmethod
    def login(username: str, password: str):
        """
        Logs in user via Keycloak Direct Access Grant
        """
        token_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/token"
        payload = {
            "grant_type": "password",
            "client_id": KEYCLOAK_CLIENT_ID,
            "username": username,
            "password": password,
        }
        if KEYCLOAK_CLIENT_SECRET:
            payload["client_secret"] = KEYCLOAK_CLIENT_SECRET

        response = requests.post(token_url, data=payload)
        if response.status_code != 200:
            raise Exception(f"Login failed: {response.text}")
        return response.json()

    @staticmethod
    def get_userinfo(access_token: str):
        """
        Fetches user info from Keycloak /userinfo endpoint
        """
        userinfo_url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/protocol/openid-connect/userinfo"
        headers = {"Authorization": f"Bearer {access_token}"}
        response = requests.get(userinfo_url, headers=headers)
        if response.status_code != 200:
            raise Exception(f"Failed to fetch user info: {response.text}")
        return response.json()


# Singleton instance for your route to use
authService = AuthService()


