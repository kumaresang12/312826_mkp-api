from typing import Dict, Any, List, Tuple


class AgentManifestValidator:
    
    """Validates agent manifests against required schema and best practices"""
    
    REQUIRED_FIELDS = {
        "assetType": str,
        "stepName": str,
        "runtime": dict,
        "packaging": dict
    }
    
    RUNTIME_REQUIRED = ["language", "python_version"]
    PACKAGING_REQUIRED = ["entrypoint"]
    ENTRYPOINT_REQUIRED = ["type", "route"]
    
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
        
        # Validate stepName (agent name)
        if "stepName" in manifest:
            step_name = manifest["stepName"]
            if not step_name or step_name == "":
                errors.append("stepName cannot be empty")
        
        # Validate version if present
        if "version" not in manifest:
            warnings.append("Missing version field - recommended for tracking")
        
        # Validate description if present
        if "description" not in manifest:
            warnings.append("Missing description field - recommended for documentation")
        
        # Validate packaging section
        if "packaging" in manifest:
            packaging = manifest["packaging"]
            for field in AgentManifestValidator.PACKAGING_REQUIRED:
                if field not in packaging:
                    errors.append(f"Missing required packaging field: {field}")
            
            # Validate entrypoint within packaging
            if "entrypoint" in packaging:
                entrypoint = packaging["entrypoint"]
                for field in AgentManifestValidator.ENTRYPOINT_REQUIRED:
                    if field not in entrypoint:
                        errors.append(f"Missing required packaging.entrypoint field: {field}")
                
                if "health_route" not in entrypoint:
                    warnings.append("Missing health_route in packaging.entrypoint - recommended for production")
        
        # Validate runtime section
        if "runtime" in manifest:
            runtime = manifest["runtime"]
            for field in AgentManifestValidator.RUNTIME_REQUIRED:
                if field not in runtime:
                    errors.append(f"Missing required runtime field: {field}")
            
            if "port" not in runtime:
                warnings.append("No port specified in runtime - using default 8080")
            
            if "image" in runtime and isinstance(runtime["image"], dict):
                if "resources" not in runtime["image"]:
                    warnings.append("No resource limits specified - recommended for production")
                
                if "ref" not in runtime["image"]:
                    warnings.append("No image reference specified in runtime.image")
        
        # Check environment/LLM configuration completeness
        if "environment" in manifest:
            env_config = manifest["environment"]
            env_required = ["provider", "endpoint", "api_key", "model_deployment"]
            for field in env_required:
                if field not in env_config:
                    warnings.append(f"Environment configuration missing field: {field}")
                else:
                    value = str(env_config[field])
                    if "###" in value or "****" in value or value == "NA":
                        warnings.append(f"Environment field '{field}' contains placeholder or NA value")
        
        # Check secrets for unresolved placeholders
        if "packaging" in manifest and "secrets" in manifest["packaging"]:
            secrets = manifest["packaging"]["secrets"]
            if "required" in secrets and len(secrets["required"]) > 0:
                for secret in secrets["required"]:
                    if "value" in secret:
                        value = str(secret.get("value", ""))
                        if "###" in value or "****" in value:
                            warnings.append(f"Secret '{secret.get('name')}' contains unresolved placeholder")
        
        # Validate deployment section if present
        if "deployment" in manifest:
            deployment = manifest["deployment"]
            
            if "service_endpoint" in deployment:
                service_ep = deployment["service_endpoint"]
                if "port" not in service_ep:
                    warnings.append("Missing port in deployment.service_endpoint")
            
            if "invocation_endpoint" in deployment:
                invocation_ep = deployment["invocation_endpoint"]
                if "route" not in invocation_ep:
                    warnings.append("Missing route in deployment.invocation_endpoint")
            
            if "health" in deployment:
                health = deployment["health"]
                if "readiness" not in health and "liveness" not in health:
                    warnings.append("Missing health check configuration - recommended for production")
        
        return len(errors) == 0, errors, warnings
