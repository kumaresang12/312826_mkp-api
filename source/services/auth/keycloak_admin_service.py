import os
import requests

BASE_URL = os.getenv("KEYCLOAK_BASE_URL")
REALM = os.getenv("KEYCLOAK_REALM")
CLIENT_ID = os.getenv("KEYCLOAK_CLIENT_ID")
CLIENT_SECRET = os.getenv("KEYCLOAK_CLIENT_SECRET")

def get_admin_token():
    url = f"{BASE_URL}/realms/{REALM}/protocol/openid-connect/token"

    data = {
        "grant_type": "client_credentials",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
    }

    response = requests.post(url, data=data)
    response.raise_for_status()
    return response.json()["access_token"]


def get_headers(token):
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
    }

def create_group(group_name: str):
    token = get_admin_token()
    headers = get_headers(token)

    groups_url = f"{BASE_URL}/admin/realms/{REALM}/groups"
    response = requests.get(groups_url, headers=headers)
    response.raise_for_status()

    groups = response.json()
    if any(g["name"] == group_name for g in groups):
        return {"success": False, "message": "Group already exists"}

    response = requests.post(groups_url, json={"name": group_name}, headers=headers)

    if response.status_code in (201, 204):
        return {"success": True, "message": "Group created successfully"}

    raise Exception(response.text)


def get_group(group_name: str, token: str):
    headers = get_headers(token)
    url = f"{BASE_URL}/admin/realms/{REALM}/groups"

    response = requests.get(url, headers=headers)
    response.raise_for_status()

    for group in response.json():
        if group["name"] == group_name:
            return group

    return None


def add_user_to_group(username: str, group_name: str):
    token = get_admin_token()
    headers = get_headers(token)

    user = get_user(username, token)
    if not user:
        return {"success": False, "message": "User not found"}

    group = get_group(group_name, token)
    if not group:
        return {"success": False, "message": "Group not found"}

    user_groups_url = f"{BASE_URL}/admin/realms/{REALM}/users/{user['id']}/groups"
    user_groups = requests.get(user_groups_url, headers=headers).json()

    if any(g["id"] == group["id"] for g in user_groups):
        return {"success": False, "message": "User already in group"}

    add_url = f"{user_groups_url}/{group['id']}"
    response = requests.put(add_url, headers=headers)

    if response.status_code in (204, 201):
        return {"success": True, "message": "User added to group successfully"}

    raise Exception(response.text)

def get_user(username: str, token: str):
    headers = get_headers(token)

    url = f"{BASE_URL}/admin/realms/{REALM}/users"
    params = {"username": username}

    response = requests.get(url, headers=headers, params=params)
    response.raise_for_status()

    users = response.json()
    return users[0] if users else None

def get_role(role_name: str, token: str):
    headers = get_headers(token)
    url = f"{BASE_URL}/admin/realms/{REALM}/roles/{role_name}"

    response = requests.get(url, headers=headers)

    if response.status_code == 404:
        return None

    response.raise_for_status()
    return response.json()


def assign_role_to_user(username: str, role_name: str):
    token = get_admin_token()
    headers = get_headers(token)

    user = get_user(username, token)
    if not user:
        return {"success": False, "message": "User not found"}

    role = get_role(role_name, token)
    if not role:
        return {"success": False, "message": "Role not found"}

    role_url = f"{BASE_URL}/admin/realms/{REALM}/users/{user['id']}/role-mappings/realm"
    existing_roles = requests.get(role_url, headers=headers).json()

    if any(r["name"] == role_name for r in existing_roles):
        return {"success": False, "message": "Role already assigned"}

    response = requests.post(role_url, json=[role], headers=headers)

    if response.status_code in (204, 201):
        return {"success": True, "message": "Role assigned successfully"}

    raise Exception(response.text)
