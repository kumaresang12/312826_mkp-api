from typing import Dict, Any, List, Tuple, Optional


class KubernetesResourceValidator:
    """Validates Kubernetes resources for correct schema and deployability"""
    
    # Correct API versions for each resource type
    CORRECT_API_VERSIONS = {
        "Deployment": "apps/v1",
        "Service": "v1",
        "ConfigMap": "v1",
        "Secret": "v1",
        "ServiceAccount": "v1",
        "StatefulSet": "apps/v1",
        "DaemonSet": "apps/v1",
        "Job": "batch/v1",
        "CronJob": "batch/v1"
    }
    
    @staticmethod
    def validate_api_versions(resources: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate that all resources have correct apiVersions
        
        Returns:
            tuple: (is_valid, errors)
        """
        errors = []
        
        manifests = resources.get("manifests", {})
        
        for resource_name, resource in manifests.items():
            if not resource or not isinstance(resource, dict):
                continue
            
            kind = resource.get("kind")
            api_version = resource.get("apiVersion")
            
            if not kind:
                errors.append(f"{resource_name}: Missing 'kind' field")
                continue
            
            if not api_version:
                errors.append(f"{resource_name}: Missing 'apiVersion' field")
                continue
            
            # Check if apiVersion is correct for the kind
            expected_version = KubernetesResourceValidator.CORRECT_API_VERSIONS.get(kind)
            if expected_version and api_version != expected_version:
                errors.append(
                    f"{resource_name}: Incorrect apiVersion '{api_version}' for {kind}. "
                    f"Should be '{expected_version}'"
                )
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_security_contexts(resources: Dict[str, Any]) -> tuple[bool, List[str]]:
        """
        Validate security context placement and fields
        
        Returns:
            tuple: (is_valid, errors)
        """
        errors = []
        
        manifests = resources.get("manifests", {})
        deployment = manifests.get("deployment")
        
        if deployment and deployment.get("kind") == "Deployment":
            try:
                pod_spec = deployment["spec"]["template"]["spec"]
                
                # Check pod-level security context
                pod_security = pod_spec.get("securityContext", {})
                
                # Pod-level securityContext should only have: runAsUser, runAsGroup, fsGroup, etc.
                # NOT: allowPrivilegeEscalation, readOnlyRootFilesystem, capabilities
                invalid_pod_fields = ["allowPrivilegeEscalation", "readOnlyRootFilesystem", "capabilities", "privileged"]
                for field in invalid_pod_fields:
                    if field in pod_security:
                        errors.append(
                            f"deployment: '{field}' should be in container securityContext, not pod securityContext"
                        )
                
                # Check container-level security context
                containers = pod_spec.get("containers", [])
                for idx, container in enumerate(containers):
                    container_security = container.get("securityContext", {})
                    
                    # Ensure container securityContext exists for production
                    if not container_security:
                        errors.append(f"deployment: container[{idx}] missing securityContext")
                
            except (KeyError, TypeError) as e:
                errors.append(f"deployment: Invalid structure - {str(e)}")
        
        return len(errors) == 0, errors
    
    @staticmethod
    def validate_all(resources: Dict[str, Any]) -> tuple[bool, List[str], List[str]]:
        """
        Run all validations on Kubernetes resources
        
        Returns:
            tuple: (is_valid, errors, warnings)
        """
        all_errors = []
        warnings = []
        
        # Validate API versions
        api_valid, api_errors = KubernetesResourceValidator.validate_api_versions(resources)
        all_errors.extend(api_errors)
        
        # Validate security contexts
        sec_valid, sec_errors = KubernetesResourceValidator.validate_security_contexts(resources)
        all_errors.extend(sec_errors)
        
        return len(all_errors) == 0, all_errors, warnings
