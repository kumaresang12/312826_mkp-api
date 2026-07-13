import requests
import os

KEYCLOAK_BASE_URL = os.getenv("KEYCLOAK_BASE_URL")
KEYCLOAK_REALM = os.getenv("KEYCLOAK_REALM")

def get_keycloak_openid_config():
    url = f"{KEYCLOAK_BASE_URL}/realms/{KEYCLOAK_REALM}/.well-known/openid-configuration"
    return requests.get(url).json()

def get_keycloak_public_key():
    config = get_keycloak_openid_config()
    jwks_uri = config["jwks_uri"]
    jwks = requests.get(jwks_uri).json()
    return jwks

def get_issuer():
    return get_keycloak_openid_config()["issuer"]

