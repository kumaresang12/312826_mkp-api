import os
import re
import json
from typing import Dict, Any, Optional, List, Tuple


class PlaceholderService:
    """Resolves placeholder values in manifest using environment variables"""
    
    @staticmethod
    def resolve(manifest: Dict[str, Any], env_vars: Optional[Dict[str, str]] = None) -> tuple[Dict[str, Any], List[str]]:
        """
        Replace placeholder markers with actual values from environment
        
        Searches for patterns like ###PLACEHOLDER### and replaces them with
        corresponding environment variable values.
        
        Args:
            manifest: Manifest dictionary containing placeholders
            env_vars: Optional dictionary of environment variables to use
            
        Returns:
            tuple: (resolved_manifest, list of unresolved placeholders)
        """
        print("inside resolve")
        manifest_str = json.dumps(manifest)
        unresolved = []
        
        placeholders = re.findall(r'###([A-Z_]+)###', manifest_str)
        
        for placeholder in set(placeholders):
            value = None
            if env_vars and placeholder in env_vars:
                value = env_vars[placeholder]
            else:
                value = os.getenv(placeholder)
            
            if value:
                manifest_str = manifest_str.replace(f'###{placeholder}###', value)
            else:
                unresolved.append(placeholder)
        
        resolved_manifest = json.loads(manifest_str)
        return resolved_manifest, unresolved
