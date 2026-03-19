import hvac
from hvac.exceptions import InvalidRequest
import asyncio
import os

def ensure_kv_v2_mounted(client: hvac.Client, mount_point: str):
    mounts = client.sys.list_mounted_secrets_engines()
    if mounts and (mount_point + '/') in mounts:
        mount_info = mounts[mount_point + '/']
        if mount_info['type'] == 'kv':
            options = mount_info.get('options', {})
            if options.get('version') == '2':
                return  # KV v2 already mounted
            else:
                raise Exception(f"KV engine at '{mount_point}' is not version 2")
        else:
            raise Exception(f"Mount point '{mount_point}' exists but is not a KV engine")
    else:
        # Enable KV v2
        client.sys.enable_secrets_engine(
            backend_type='kv',
            path=mount_point,
            options={'version': '2'}
        )

# get vault client 
def get_vault_client():
    vault_url = 'http://vault:8200'
    vault_token = os.getenv('VAULT_TOKEN')
    mount_point = 'secret'
    client = hvac.Client(url=vault_url, token=vault_token)
    if not client.is_authenticated():
        raise Exception("Vault authentication failed")
    ensure_kv_v2_mounted(client, mount_point)
    return client