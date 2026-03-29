import json
import re
from datetime import datetime
from typing import Dict, Any, Optional, List

from services.k8sVersionService import KubernetesVersionDetector
from services.resourceValidatorService import KubernetesResourceValidator


class KubernetesManifestGenerator:
    """
    Generates production-ready Kubernetes manifests from agent definitions

    Uses LLM-powered generation with template fallback to create complete
    Kubernetes resource manifests including Deployment, Service, ConfigMap,
    Secret, and ServiceAccount.
    """

    def __init__(self, k8s_version: str = "1.30", llm_analyzer: Optional['LLMAnalyzer'] = None):
        """
        Initialize manifest generator

        Args:
            k8s_version: Target Kubernetes version
            llm_analyzer: Optional LLM analyzer for intelligent generation
        """
        self.k8s_version = k8s_version
        self.features = KubernetesVersionDetector.get_version_features(k8s_version)
        self.llm_analyzer = llm_analyzer

    def generate_manifests(self, manifest: Dict[str, Any], repourl: Optional[str] = None) -> Dict[str, Any]:
        """
        Generate complete set of Kubernetes manifests

        Attempts LLM-powered generation first, falls back to templates if needed.
        All generated resources are validated before return.

        Args:
            manifest: Agent manifest dictionary

        Returns:
            Dictionary containing all generated Kubernetes resources
        """
        metadata = manifest.get("metadata", {})
        name = manifest.get("stepName", "unknown-agent")
        version = manifest.get("version", "1.0.0")

        print(f"Generating Kubernetes manifests for {name} v{version}")

        if not self.llm_analyzer:
            print("LLM Analyzer not available, using template generation")
            return self._fallback_generation(manifest, repourl)

        try:
            k8s_resources = self._generate_with_llm(manifest, repourl)

            result = {
                "metadata": {
                    "generated_at": datetime.utcnow().isoformat(),
                    "kubernetes_version": self.k8s_version,
                    "agent_name": name,
                    "agent_version": version,
                    "generation_method": "llm"
                },
                "manifests": k8s_resources
            }

            print("Validating generated Kubernetes resources...")
            is_valid, errors, warnings = KubernetesResourceValidator.validate_all(result)

            if not is_valid:
                print(f"Generated resources have validation errors:")
                for error in errors:
                    print(f"   - {error}")
                print("Using template generation due to validation errors")
                return self._fallback_generation(manifest, repourl)

            if warnings:
                for warning in warnings:
                    print(f"{warning}")

            print("Generated resources passed validation")
            return result

        except Exception as e:
            print(f"LLM generation failed: {str(e)}, using templates")
            return self._fallback_generation(manifest, repourl)

    def _get_ingress_host(self) -> str:
        """
        Extract host from APP_URL environment variable
        """
        import os
        from urllib.parse import urlparse

        app_url = os.getenv("APP_URL")
        if not app_url:
            print("APP_URL not set, using fallback host")
            return "APP_URL not set"
        try:
            parsed = urlparse(app_url)
            if parsed.hostname:
                return parsed.hostname
        except Exception as e:
            print(f"Failed to parse APP_URL: {e}")

        return "APP_URL not set"

    def _build_image_ref(self, manifest: Dict[str, Any], repourl: Optional[str]) -> str:
        name = manifest.get("stepName", "unknown-agent").lower().strip()
    
        if not repourl:
            raise ValueError("repourl is required to construct image")

        repo = re.sub(r"^https?://", "", repourl).rstrip("/")
        repo = repo.replace("/gitlab", "")
    
        return f"{repo}/{name}:latest"

    def _generate_with_llm(self, manifest: Dict[str, Any], repourl: Optional[str]) -> Dict[str, Any]:
        """
        Generate Kubernetes resources using LLM intelligence

        Args:
            manifest: Agent manifest dictionary

        Returns:
            Dictionary of generated Kubernetes resources
        """
        manifest_str = json.dumps(manifest, indent=2)

        runtime = manifest.get("runtime", {})
        port = runtime.get("port", 8080)
        observability = manifest.get("observability", {})
        log_level = observability.get("logging", {}).get("level", "info")
        metadata = manifest.get("metaData", {})
        name = manifest.get("stepName", "unknown-agent")
        entrypoints = manifest.get("packaging", {}).get("entrypoint", {})
        health_route = entrypoints.get("healthRoute", "/healthz")

        host = self._get_ingress_host()
        route = manifest.get("deployment", {}).get("invocation_endpoint", {}).get("route", "")
        service_port = manifest.get("deployment", {}).get("service_endpoint", {}).get("port", "")

        config_params = {}
        configuration = manifest.get("configuration", {})
        if configuration and "parameters" in configuration:
            for param in configuration["parameters"]:
                param_name = param.get("name")
                param_value = param.get("default")

                if param_name and param_value:
                    param_value_str = str(param_value)
                    if not param_value_str.startswith("###") and param_name not in [
                        "AZURE_OPENAI_API_KEY",
                        "AZURE_OPENAI_ENDPOINT",
                        "AZURE_OPENAI_MODEL",
                        "TEMPERATURE",
                        "AZURE_OPENAI_API_VERSION"
                    ]:
                        config_params[param_name] = param_value_str

        config_params["PORT"] = str(port)
        config_params["ENVIRONMENT"] = "production"
        config_params["LOG_LEVEL"] = log_level

        # Extract secret keys for placeholder generation
        secrets_config = manifest.get("secrets", {})
        secret_keys = []
        if secrets_config and "required" in secrets_config:
            for secret_item in secrets_config["required"]:
                secret_name = secret_item.get("name")
                if secret_name:
                    secret_keys.append(secret_name)

        if "API_KEY" not in secret_keys:
            secret_keys.append("API_KEY")
        if "AZURE_OPENAI_ENDPOINT" not in secret_keys:
            secret_keys.append("AZURE_OPENAI_ENDPOINT")

        config_params_str = json.dumps(config_params, indent=2)
        secret_keys_str = json.dumps(secret_keys, indent=2)

        prompt = f"""You are a Kubernetes expert. Generate production-ready Kubernetes manifests for this AI agent.

Agent Name: {name}
Port: {port}
Health Check Path: {health_route}
Kubernetes Version: {self.k8s_version}

ConfigMap Data (non-sensitive):
{config_params_str}

Secret Keys (create placeholders):
{secret_keys_str}

Full Agent Manifest:
{manifest_str}

Generate the following resources with these CRITICAL requirements:

**API VERSIONS (MUST BE EXACT):**
- Deployment: apiVersion MUST be "apps/v1"
- Service: apiVersion MUST be "v1"
- ConfigMap: apiVersion MUST be "v1"
- Secret: apiVersion MUST be "v1"
- ServiceAccount: apiVersion MUST be "v1"

**SECURITY CONTEXT RULES:**
Pod-level securityContext can ONLY have: runAsUser, runAsGroup, fsGroup
Container-level securityContext must have: allowPrivilegeEscalation, capabilities, readOnlyRootFilesystem

**DEPLOYMENT:**
- Use image: {runtime.get("image", {}).get("ref", f"your-registry/{name}:latest")}
- Container port: {port}
- Resources: requests (250m CPU, 512Mi memory), limits (1 CPU, 1Gi memory)
- Mount /tmp as emptyDir
- Reference {name}-config ConfigMap and {name}-secrets Secret

**SERVICE:**
- Port MUST be 80
- targetPort MUST be {service_port}
 
**CONFIGMAP:**
- Name: {name}-config
- Use exact data from ConfigMap data above

**SECRET:**
- Name: {name}-secrets
- Create placeholders: "<KEY_NAME_VALUE>" format

**SERVICEACCOUNT:**
- Name: {name}
- automountServiceAccountToken: false

**INGRESS:**
- apiVersion MUST be "networking.k8s.io/v1"
- ingressClassName MUST be "nginx"
- Host MUST be "{host}"
- Path MUST be "/{route}"
- Backend service name: {name}
- Backend service port: {service_port}
- pathType: ImplementationSpecific

Return ONLY valid JSON in format:
{{
  "deployment": {{...}},
  "service": {{...}},
  "configmap": {{...}},
  "secret": {{...}},
  "service_account": {{...}},
  "ingress": {{...}}
}}"""

        try:
            response = self.llm_analyzer.client.chat.completions.create(
                model=self.llm_analyzer.model,
                messages=[
                    {
                        "role": "system",
                        "content": "You are a Kubernetes expert. Generate production-ready manifests as valid JSON. Return ONLY JSON."
                    },
                    {
                        "role": "user",
                        "content": prompt
                    }
                ],
                temperature=0.1,
                max_tokens=4000
            )

            resources_str = response.choices[0].message.content.strip()
            resources_str = re.sub(r'```json\s*|\s*```', '', resources_str)
            resources_str = re.sub(r'```\s*|\s*```', '', resources_str)

            k8s_resources = json.loads(resources_str)

            required_resources = ["deployment", "service", "configmap", "secret", "service_account"]
            for resource in required_resources:
                if resource not in k8s_resources:
                    print(f"Missing resource: {resource}")

            print(f"LLM generated {len(k8s_resources)} Kubernetes resources")

            k8s_resources = self._post_process_resources(k8s_resources, manifest, config_params, secret_keys, repourl)

            return k8s_resources

        except json.JSONDecodeError as e:
            print(f"Failed to parse LLM output as JSON: {str(e)}")
            raise
        except Exception as e:
            print(f"LLM generation error: {str(e)}")
            raise

    def _post_process_resources(self, resources: Dict[str, Any], manifest: Dict[str, Any], config_params: Dict[str, str], secret_keys: List[str], repourl: Optional[str]) -> Dict[str, Any]:
        metadata = manifest.get("metaData", {})
        runtime = manifest.get("runtime", {})
        port = runtime.get("port", 8080)
        name = manifest.get("stepName", "unknown-agent")
        image_ref = self._build_image_ref(manifest, repourl)
        entrypoints = manifest.get("packaging", {}).get("entrypoint", {})
        health_route = entrypoints.get("healthRoute", "/healthz")

        print("Post-processing resources...")

        # Ensure correct API versions
        if "deployment" in resources:
            deployment = resources["deployment"]
            if deployment.get("kind") == "Deployment":
                deployment["apiVersion"] = "apps/v1"

        if "service" in resources:
            resources["service"]["apiVersion"] = "v1"

        if "configmap" in resources:
            resources["configmap"]["apiVersion"] = "v1"

        if "secret" in resources:
            secret = resources["secret"]
            secret["apiVersion"] = "v1"
            secret["kind"] = "Secret"
            secret["type"] = "Opaque"

            if "data" in secret and "stringData" not in secret:
                    secret["stringData"] = secret.pop("data")
            elif "data" in secret:
                secret.pop("data")

            if "stringData" not in secret:
                secret["stringData"] = {}

        if "service_account" in resources:
            resources["service_account"]["apiVersion"] = "v1"

        # Deployment fixes
        if "deployment" in resources:
            deployment = resources["deployment"]
        
            if "spec" in deployment and "template" in deployment["spec"]:
                template_spec = deployment["spec"]["template"]["spec"]

                # if "securityContext" not in template_spec:
                #     template_spec["securityContext"] = {}
                #
                # pod_security = template_spec["securityContext"]
                #
                # for field in ["allowPrivilegeEscalation", "readOnlyRootFilesystem", "capabilities", "privileged"]:
                #     if field in pod_security:
                #         del pod_security[field]
                #
                # pod_security["runAsNonRoot"] = True
                # pod_security["runAsUser"] = 1000
                # pod_security["fsGroup"] = 1000
        
                containers = template_spec.get("containers", [])
                if containers:
                    container = containers[0]
        
                    if container.get("image") != image_ref:
                        container["image"] = image_ref
        
                    ports = container.get("ports", [])
                    if not ports or ports[0].get("containerPort") != port:
                        container["ports"] = [{
                            "containerPort": port,
                            "name": "http",
                            "protocol": "TCP"
                        }]

                    # if "securityContext" not in container:
                    #     container["securityContext"] = {}
                    #
                    # container_security = container["securityContext"]
                    # container_security["allowPrivilegeEscalation"] = False
                    # container_security["readOnlyRootFilesystem"] = False
                    # container_security["runAsNonRoot"] = True
                    #
                    # if "capabilities" not in container_security:
                    #     container_security["capabilities"] = {"drop": ["ALL"]}
        
                    if "readinessProbe" in container:
                        probe = container["readinessProbe"]
                        if "httpGet" in probe:
                            probe["httpGet"]["path"] = health_route
                            probe["httpGet"]["port"] = port
        
                    if "livenessProbe" in container:
                        probe = container["livenessProbe"]
                        if "httpGet" in probe:
                            probe["httpGet"]["path"] = health_route
                            probe["httpGet"]["port"] = port
        
                if "envFrom" not in container:
                    container["envFrom"] = []
        
                has_configmap_ref = False
                has_secret_ref = False
        
                for env_from in container["envFrom"]:
                    if "configMapRef" in env_from:
                        has_configmap_ref = True
                        env_from["configMapRef"]["name"] = f"{name}-config"
                    if "secretRef" in env_from:
                        has_secret_ref = True
                        env_from["secretRef"]["name"] = f"{name}-secrets"
        
                if not has_configmap_ref:
                    container["envFrom"].append({
                        "configMapRef": {"name": f"{name}-config"}
                    })
        
                if not has_secret_ref:
                    container["envFrom"].append({
                        "secretRef": {"name": f"{name}-secrets"}
                    })

        # Service fix
        if "service" in resources:
            service = resources["service"]
            if "spec" in service and "ports" in service["spec"]:
                service_ports = service["spec"]["ports"]
                if service_ports:
                    service_ports[0]["targetPort"] = port

        # ConfigMap fix
        if "configmap" in resources:
            configmap = resources["configmap"]
            if "data" not in configmap:
                configmap["data"] = {}

            for key, value in config_params.items():
                configmap["data"][key] = value

        # Secret fix
        if "secret" in resources:
            secret = resources["secret"]
            if "stringData" not in secret:
                secret["stringData"] = {}

            if "data" in secret:
                secret.pop("data")

            for key in secret_keys:
                if key not in secret["stringData"]:
                    secret["stringData"][key] = f"REPLACE_WITH_{key}"

        if "ingress" not in resources:
            print("Ingress missing → creating fallback ingress")

            host = self._get_ingress_host()
            route = manifest.get("deployment", {}).get("invocation_endpoint", {}).get("route", "")
            service_port = manifest.get("deployment", {}).get("service_endpoint", {}).get("port", 80)

            ingress_name = f"{name}-{route}" if route else f"{name}-ingress"

            resources["ingress"] = {
                "apiVersion": "networking.k8s.io/v1",
                "kind": "Ingress",
                "metadata": {
                    "name": ingress_name,
                    "annotations": {
                        "kubernetes.io/ingress.class": "nginx"
                    }
                },
                "spec": {
                    "ingressClassName": "nginx",
                    "rules": [
                        {
                            "host": host,
                            "http": {
                                "paths": [
                                    {
                                        "path": f"/{route}" if route else "/",
                                        "pathType": "ImplementationSpecific",
                                        "backend": {
                                            "service": {
                                                "name": name,
                                                "port": {
                                                    "number": service_port
                                                }
                                            }
                                        }
                                    }
                                ]
                            }
                        }
                    ]
                }
            }

        print("Post-processing complete")

        return resources

    def _fallback_generation(self, manifest: Dict[str, Any], repourl: Optional[str]) -> Dict[str, Any]:
        metadata = manifest.get("metaData", {})
        version = manifest.get("version", "1.0.0")
        runtime = manifest.get("runtime", {})
        port = runtime.get("port", 8080)
        name = manifest.get("stepName", "unknown-agent")
        image_ref = self._build_image_ref(manifest, repourl)
        entrypoints = manifest.get("packaging", {}).get("entrypoint", {})
        health_route = entrypoints.get("healthRoute", "/healthz")

        print("Using fallback template generation")

        deployment = {
            "apiVersion": "apps/v1",
            "kind": "Deployment",
            "metadata": {
                "name": name,
                "labels": {"app": name, "version": version}
            },
            "spec": {
                "replicas": 1,
                "selector": {"matchLabels": {"app": name}},
                "template": {
                    "metadata": {"labels": {"app": name, "version": version}},
                    "spec": {
                        "serviceAccountName": name,
                        "containers": [{
                            "name": name,
                            "image": image_ref,
                            "imagePullPolicy": "IfNotPresent",
                            "ports": [{"containerPort": port, "name": "http", "protocol": "TCP"}],
                            "env": [
                                {"name": "POD_NAME", "valueFrom": {"fieldRef": {"fieldPath": "metadata.name"}}},
                                {"name": "POD_NAMESPACE", "valueFrom": {"fieldRef": {"fieldPath": "metadata.namespace"}}},
                                {"name": "POD_IP", "valueFrom": {"fieldRef": {"fieldPath": "status.podIP"}}}
                            ],
                            "envFrom": [
                                {"configMapRef": {"name": f"{name}-config"}},
                                {"secretRef": {"name": f"{name}-secrets"}}
                            ],
                            "resources": {
                                "requests": {"cpu": "250m", "memory": "512Mi"},
                                "limits": {"cpu": "1000m", "memory": "1Gi"}
                            },
                            #"securityContext": {
                            #    "allowPrivilegeEscalation": False,
                            #    "readOnlyRootFilesystem": False,
                            #    "runAsNonRoot": True,
                            #    "capabilities": {"drop": ["ALL"]}
                            #},
                            "volumeMounts": [{"name": "tmp", "mountPath": "/tmp"}]
                        }],
                        "volumes": [{"name": "tmp", "emptyDir": {}}]
                    }
                }
            }
        }
        
        host = self._get_ingress_host()
        route = manifest.get("deployment", {}).get("invocation_endpoint", {}).get("route", "")
        service_port = manifest.get("deployment", {}).get("service_endpoint", {}).get("port", "")


        service = {
            "apiVersion": "v1",
            "kind": "Service",
            "metadata": {"name": name, "labels": {"app": name}},
            "spec": {
                "type": "ClusterIP",
                "sessionAffinity": "ClientIP",
                "ports": [{"port": 80, "targetPort": service_port, "protocol": "TCP", "name": "http"}],
                "selector": {"app": name}
            }
        }

        configmap = {
            "apiVersion": "v1",
            "kind": "ConfigMap",
            "metadata": {"name": f"{name}-config", "labels": {"app": name}},
            "data": {
                "PORT": str(port),
                "ENVIRONMENT": "production",
                "LOG_LEVEL": "info"
            }
        }

        secret = {
            "apiVersion": "v1",
            "kind": "Secret",
            "metadata": {"name": f"{name}-secrets", "labels": {"app": name}},
            "type": "Opaque",
            "stringData": {
                "API_KEY": "REPLACE_WITH_API_KEY",
                "AZURE_OPENAI_ENDPOINT": "REPLACE_WITH_AZURE_OPENAI_ENDPOINT"
            }
        }

        service_account = {
            "apiVersion": "v1",
            "kind": "ServiceAccount",
            "metadata": {"name": name, "labels": {"app": name}},
            "automountServiceAccountToken": False
        }

        # ✅ NEW: Ingress

        ingress = {
            "apiVersion": "networking.k8s.io/v1",
            "kind": "Ingress",
            "metadata": {
                "name": f"{name}-{route}" if route else f"{name}-ingress",
                "annotations": {
                    "kubernetes.io/ingress.class": "nginx"
                }
            },
            "spec": {
                "ingressClassName": "nginx",
                "rules": [
                    {
                        "host": host,
                        "http": {
                            "paths": [
                                {
                                    "path": f"/{route}" if route else "/",
                                    "pathType": "ImplementationSpecific",
                                    "backend": {
                                        "service": {
                                            "name": name,
                                            "port": {"number": service_port}
                                        }
                                    }
                                }
                            ]
                        }
                    }
                ]
            }
        }

        return {
            "metadata": {
                "generated_at": datetime.utcnow().isoformat(),
                "kubernetes_version": self.k8s_version,
                "agent_name": name,
                "agent_version": version,
                "generation_method": "fallback"
            },
            "manifests": {
                "deployment": deployment,
                "service": service,
                "configmap": configmap,
                "secret": secret,
                "service_account": service_account,
                "ingress": ingress
            }
        }
