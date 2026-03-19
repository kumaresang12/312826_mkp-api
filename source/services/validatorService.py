from typing import Dict, Any, List, Tuple


class AgentManifestValidator:
    
    """Validates agent manifests against required schema and best practices"""
    
    REQUIRED_FIELDS = {
        "apiVersion": str,
        "kind": str,
        "metadata": dict,
        "entrypoints": dict,
        "runtime": dict
    }
    
    METADATA_REQUIRED = ["name", "version", "description"]
    ENTRYPOINTS_REQUIRED = ["type", "route"]
    RUNTIME_REQUIRED = ["language", "pythonVersion"]
    
    @staticmethod
    def validate(manifest: Dict[str, Any]) -> tuple[bool, List[str], List[str]]:
        """
        Validate manifest structure and completeness
        
        Checks for required fields, proper data types, and completeness
        of configuration sections. Also identifies best practice violations.
        
        Args:
            manifest: Agent manifest dictionary to validate
            
        Returns:
            tuple: (is_valid, list of errors, list of warnings)
        """
        errors = []
        warnings = []
        
        # Validate top-level required fields
        for field, field_type in AgentManifestValidator.REQUIRED_FIELDS.items():
            if field not in manifest:
                errors.append(f"Missing required field: {field}")
            elif not isinstance(manifest.get(field), field_type):
                errors.append(f"Field '{field}' must be of type {field_type.__name__}")
        
        # Validate metadata section
        if "metadata" in manifest:
            metadata = manifest["metadata"]
            for field in AgentManifestValidator.METADATA_REQUIRED:
                if field not in metadata:
                    errors.append(f"Missing required metadata field: {field}")
        
        # Validate entrypoints section
        if "entrypoints" in manifest:
            entrypoints = manifest["entrypoints"]
            for field in AgentManifestValidator.ENTRYPOINTS_REQUIRED:
                if field not in entrypoints:
                    errors.append(f"Missing required entrypoints field: {field}")
            
            if "healthRoute" not in entrypoints:
                warnings.append("Missing healthRoute in entrypoints - recommended for production")
        
        # Validate runtime section
        if "runtime" in manifest:
            runtime = manifest["runtime"]
            for field in AgentManifestValidator.RUNTIME_REQUIRED:
                if field not in runtime:
                    errors.append(f"Missing required runtime field: {field}")
            
            if "port" not in runtime and "image" not in runtime:
                warnings.append("No port specified in runtime - using default 8080")
            
            if "image" in runtime and isinstance(runtime["image"], dict):
                if "resources" not in runtime["image"]:
                    warnings.append("No resource limits specified - recommended for production")
        
        # Validate API version format
        if "apiVersion" in manifest:
            api_version = manifest["apiVersion"]
            if "/" not in api_version:
                errors.append("apiVersion should be in format 'group/version'")
        
        # Check LLM configuration completeness
        if "llm" in manifest:
            llm_config = manifest["llm"]
            llm_required = ["provider", "endpoint", "apiKey", "modelDeployment"]
            for field in llm_required:
                if field not in llm_config:
                    warnings.append(f"LLM configuration missing field: {field}")
                else:
                    value = str(llm_config[field])
                    if "###" in value:
                        warnings.append(f"LLM field '{field}' contains unresolved placeholder")
        
        # Check secrets for unresolved placeholders
        if "secrets" in manifest:
            secrets = manifest["secrets"]
            if "required" in secrets and len(secrets["required"]) > 0:
                for secret in secrets["required"]:
                    if "value" in secret and "###" in str(secret.get("value", "")):
                        warnings.append(f"Secret '{secret.get('name')}' contains unresolved placeholder")
        
        return len(errors) == 0, errors, warnings
