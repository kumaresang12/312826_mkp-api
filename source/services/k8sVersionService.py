from typing import Dict, Any, Optional, List

class KubernetesVersionDetector:
    """Manages Kubernetes version detection and feature compatibility"""
    
    VERSION_FEATURES = {
        "1.25": {"api_version": "apiextensions.k8s.io/v1"},
        "1.26": {"api_version": "apiextensions.k8s.io/v1"},
        "1.27": {"api_version": "apiextensions.k8s.io/v1"},
        "1.28": {"api_version": "apiextensions.k8s.io/v1"},
        "1.29": {"api_version": "apiextensions.k8s.io/v1"},
        "1.30": {"api_version": "apiextensions.k8s.io/v1"}
    }
    
    @staticmethod
    def get_version_features(version: str) -> Dict[str, Any]:
        """
        Get Kubernetes feature set for specified version
        
        Args:
            version: Kubernetes version string (e.g., "1.30" or "latest")
            
        Returns:
            Dictionary of features available in that version
        """
        if version == "latest":
            version = "1.30"
        
        version = version.lstrip('v')
        
        parts = version.split('.')
        if len(parts) >= 2:
            version_key = f"{parts[0]}.{parts[1]}"
        else:
            version_key = "1.30"
        
        return KubernetesVersionDetector.VERSION_FEATURES.get(
            version_key, 
            KubernetesVersionDetector.VERSION_FEATURES["1.30"]
        )
    
    @staticmethod
    def detect_from_cluster() -> str:
        """
        Attempt to detect Kubernetes version from connected cluster
        
        Returns:
            Detected version string, defaults to "1.30" if detection fails
        """
        try:
            # This would use kubectl or K8s API in production
            # For now, return latest
            return "1.30"
        except:
            return "1.30"
