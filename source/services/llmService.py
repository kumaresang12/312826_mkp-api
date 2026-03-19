import json
import re,os
from typing import Dict, Any, List, Optional
from openai import AzureOpenAI
from fastapi import HTTPException

class LLMAnalyzer:
    """
    Uses Azure OpenAI to analyze agent manifests and Kubernetes resources
    
    Provides intelligent analysis, recommendations, and validation using
    large language models for deeper insights into agent configurations.
    """
    
    def __init__(self):
        """Initialize Azure OpenAI client with credentials from environment"""
        self.api_key = os.getenv("AZURE_OPENAI_API_KEY")
        self.endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")
        self.model = os.getenv("AZURE_OPENAI_MODEL", "genwizard-clientdemo-gpt4")
        self.api_version = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")
        
        if not self.api_key or not self.endpoint:
            raise ValueError("Azure OpenAI credentials not configured")
        
        self.client = AzureOpenAI(
            api_key=self.api_key,
            api_version=self.api_version,
            azure_endpoint=self.endpoint
        )
    
    def analyze_manifest(self, manifest: Dict[str, Any], k8s_version: str = "1.30") -> Dict[str, Any]:
        """
        Perform comprehensive analysis of agent manifest using LLM
        
        Analyzes agent architecture, security, production readiness,
        and provides actionable recommendations.
        
        Args:
            manifest: Agent manifest dictionary
            k8s_version: Target Kubernetes version
            
        Returns:
            Dictionary containing analysis text and recommendations list
            
        Raises:
            HTTPException: If LLM analysis fails
        """
        manifest_str = json.dumps(manifest, indent=2)
        
        prompt = f"""Analyze the following AI agent manifest for Kubernetes deployment on version {k8s_version}.

Manifest:
{manifest_str}

Please provide a comprehensive analysis covering:

1. **Agent Architecture**
   - Purpose and capabilities
   - LLM integration approach
   - Runtime configuration

2. **Kubernetes Deployment**
   - Resource allocation appropriateness
   - Scaling considerations for K8s {k8s_version}

3. **Security Analysis**
   - Secret management
   - Data handling and PII protection
   - API key exposure risks

4. **Production Readiness**
   - Health checks and probes
   - Observability (logging, metrics, tracing)
   - Resource limits and requests
   - Concurrency and timeout settings

5. **LLM Configuration**
   - Model selection appropriateness
   - Temperature and token settings
   - API version compatibility
   - Error handling considerations

6. **Optimization Opportunities**
   - Cost optimization
   - Performance improvements
   - Reliability enhancements

Provide specific, actionable feedback."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an expert in Kubernetes deployments, AI agent architectures, Azure OpenAI, and cloud-native applications. Provide detailed, technical, and actionable analysis."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                # temperature=0.3,
                max_completion_tokens=2500
            )
            
            analysis = response.choices[0].message.content
            recommendations = self._extract_recommendations(manifest_str, k8s_version)
            
            return {
                "analysis": analysis,
                "recommendations": recommendations
            }
            
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"LLM analysis failed: {str(e)}")

    def validate_k8s_resources_detailed(
        self, 
        k8s_manifests: Dict[str, Any], 
        original_manifest: Dict[str, Any],
        k8s_version: str = "1.30"
    ) -> Dict[str, Any]:
        """
        Perform detailed validation of generated Kubernetes resources
        
        Validates that generated resources correctly reflect the original
        manifest and checks for deployment readiness.
        
        Args:
            k8s_manifests: Generated Kubernetes resource manifests
            original_manifest: Original agent manifest
            k8s_version: Target Kubernetes version
            
        Returns:
            Detailed validation results with deployment score
        """
        manifests_str = json.dumps(k8s_manifests, indent=2)
        original_str = json.dumps(original_manifest, indent=2)
        
        metadata = original_manifest.get("metadata", {})
        runtime = original_manifest.get("runtime", {})
        entrypoints = original_manifest.get("entrypoints", {})
        
        expected_values = {
            "agent_name": metadata.get("name", "unknown"),
            "port": runtime.get("port", 8080),
            "image": runtime.get("image", {}).get("ref", ""),
            "health_route": entrypoints.get("healthRoute", "/healthz"),
            "main_route": entrypoints.get("route", "/")
        }
        
        expected_str = json.dumps(expected_values, indent=2)
        
        prompt = f"""You are a Kubernetes expert. Thoroughly validate the generated Kubernetes manifests against the original agent manifest.

ORIGINAL AGENT MANIFEST:
{original_str}

EXPECTED VALUES FROM MANIFEST:
{expected_str}

GENERATED KUBERNETES MANIFESTS:
{manifests_str}

Perform a DETAILED validation checking:

1. **Value Substitution Verification:**
   - Image reference: Is the correct image "{expected_values['image']}" used in Deployment?
   - Port mapping: Is port {expected_values['port']} correctly set in Deployment containerPort AND Service targetPort?
   - Health endpoint: Is "{expected_values['health_route']}" used in readiness and liveness probes?
   - Agent name: Is "{expected_values['agent_name']}" used consistently in all resources?
   - ConfigMap/Secret references: Do they match the naming pattern?

2. **Common Deployment Issues:**
   - Image pull failures (placeholder or non-existent images)
   - Resource requests/limits appropriateness
   - Health check timing (initialDelaySeconds, timeoutSeconds)
   - Security context (readOnlyRootFilesystem for Python apps should be false)
   - Missing or incorrectly named ConfigMaps/Secrets
   - Port mismatches between Service and Deployment
   - Volume mount issues
   - Service selector mismatches

3. **Production Readiness:**
   - Proper labels and selectors
   - Security best practices
   - Resource limits
   - Environment variable configuration

Return a JSON object with:
{{
  "is_deployable": true/false,
  "is_valid": true/false,
  "value_substitution": {{
    "image_correct": true/false,
    "port_correct": true/false,
    "health_route_correct": true/false,
    "agent_name_correct": true/false,
    "details": "explanation of any mismatches"
  }},
  "critical_issues": ["issue1", "issue2"],
  "warnings": ["warning1", "warning2"],
  "recommendations": ["rec1", "rec2"],
  "deployment_score": 0-100
}}

Return ONLY valid JSON, no markdown."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a Kubernetes expert. Analyze manifests thoroughly for value substitution and deployment issues. Return only valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                # temperature=0.1,
                max_completion_tokens=1500
            )
            
            validation_str = response.choices[0].message.content.strip()
            validation_str = re.sub(r'```json\s*|\s*```', '', validation_str)
            
            try:
                validation_result = json.loads(validation_str)
                
                if not validation_result.get("is_valid"):
                    print(f"K8s validation found issues")
                if validation_result.get("value_substitution", {}).get("details"):
                    print(f"Value substitution issues: {validation_result['value_substitution']['details']}")
                
                return validation_result
            except json.JSONDecodeError:
                print("Failed to parse LLM validation response")
                return {
                    "is_deployable": False,
                    "is_valid": False,
                    "value_substitution": {
                        "image_correct": False,
                        "port_correct": False,
                        "health_route_correct": False,
                        "agent_name_correct": False,
                        "details": "LLM validation failed to parse"
                    },
                    "critical_issues": ["LLM validation parsing failed"],
                    "warnings": [],
                    "recommendations": [],
                    "deployment_score": 0
                }
            
        except Exception as e:
            print(f"K8s validation failed: {str(e)}")
            return {
                "is_deployable": False,
                "is_valid": False,
                "value_substitution": {
                    "image_correct": False,
                    "port_correct": False,
                    "health_route_correct": False,
                    "agent_name_correct": False,
                    "details": f"LLM error: {str(e)}"
                },
                "critical_issues": [f"LLM validation error: {str(e)}"],
                "warnings": [],
                "recommendations": [],
                "deployment_score": 0
            }

    def validate_k8s_resources(self, k8s_manifests: Dict[str, Any], k8s_version: str = "1.30") -> Dict[str, Any]:
        """
        Perform simplified validation of Kubernetes resources
        
        Args:
            k8s_manifests: Generated Kubernetes manifests
            k8s_version: Target Kubernetes version
            
        Returns:
            Validation results with issues and recommendations
        """
        manifests_str = json.dumps(k8s_manifests, indent=2)
        
        prompt = f"""Validate the following Kubernetes manifests for deployment on version {k8s_version}.

Check for common issues that would prevent successful deployment:
1. Image pull failures (non-existent images)
2. Resource requests/limits that are too high or too low
3. Health check timing issues
4. Security context problems (readOnlyRootFilesystem for Python apps)
5. Missing ConfigMaps or Secrets
6. Port mismatches
7. Volume mount issues
8. Service selector mismatches

Kubernetes Manifests:
{manifests_str}

Return a JSON object with:
{{
  "is_deployable": true/false,
  "critical_issues": ["issue1", "issue2"],
  "warnings": ["warning1", "warning2"],
  "recommendations": ["rec1", "rec2"]
}}

Return ONLY valid JSON, no markdown."""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a Kubernetes expert. Analyze manifests for deployment issues and return only valid JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                # temperature=0.2,
                max_completion_tokens=1000
            )
            
            validation_str = response.choices[0].message.content.strip()
            validation_str = re.sub(r'```json\s*|\s*```', '', validation_str)
            
            try:
                validation_result = json.loads(validation_str)
                return validation_result
            except:
                return {
                    "is_deployable": True,
                    "critical_issues": [],
                    "warnings": ["LLM validation failed to parse"],
                    "recommendations": []
                }
            
        except Exception as e:
            print(f"K8s validation failed: {str(e)}")
            return {
                "is_deployable": True,
                "critical_issues": [],
                "warnings": [f"LLM validation error: {str(e)}"],
                "recommendations": []
            }
    
    def _extract_recommendations(self, manifest_str: str, k8s_version: str) -> List[str]:
        """
        Extract specific actionable recommendations from manifest
        
        Args:
            manifest_str: JSON string of manifest
            k8s_version: Target Kubernetes version
            
        Returns:
            List of up to 10 recommendations
        """
        prompt = f"""Based on this agent manifest for Kubernetes {k8s_version}, provide 7-10 specific, actionable recommendations as a JSON array.

{manifest_str}

Focus on:
- Security improvements
- Resource optimization
- Production best practices
- K8s {k8s_version} specific features
- LLM integration improvements

Return ONLY a valid JSON array of strings. Example:
["Recommendation 1", "Recommendation 2"]"""

        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a helpful assistant. Return only valid JSON arrays with no markdown formatting."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                # temperature=0.2,
                max_completion_tokens=1500
            )
            
            recommendations_str = response.choices[0].message.content.strip()
            recommendations_str = re.sub(r'```json\s*|\s*```', '', recommendations_str)
            
            try:
                recommendations = json.loads(recommendations_str)
                if isinstance(recommendations, list):
                    return recommendations[:10]
            except:
                pass
            
            lines = [r.strip('- ').strip() for r in recommendations_str.split('\n') if r.strip()]
            return lines[:10]
            
        except Exception as e:
            return [f"Unable to generate recommendations: {str(e)}"]
