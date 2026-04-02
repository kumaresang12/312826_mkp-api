import json, yaml
from fastapi import HTTPException
from fastapi.responses import JSONResponse
import os
import git
import shutil
from pathlib import Path
from services.placeholderService import PlaceholderService
from services.validatorService import AgentManifestValidator
from services.generatorService import KubernetesManifestGenerator
from services.yamlWriterService import YAMLWriterService
from services.k8sVersionService import KubernetesVersionDetector
from services.llmService import LLMAnalyzer
from services.fetchSCMConfigService import fetch_scm_config

class GenerateManifestService:
    
    @staticmethod
    async def execute(request):

        try:
            # Parse manifest
            if isinstance(request.get("manifest"), str):
                if request.get("format") == "YAML":
                    manifest = yaml.safe_load(request.get("manifest"))
                else:
                    print(request.get("manifest"))
                    manifest = json.loads(request.get("manifest"))
            else:
                manifest = request.get("manifest")

            unresolved = []
            file_path = Path("/app/k8s_manifests")
            # Replace placeholders
            if request.get("replacePlaceholders"):
                manifest, unresolved = PlaceholderService.resolve(manifest)

            # Validate manifest
            is_valid, errors, warnings = AgentManifestValidator.validate(manifest)

            if unresolved:
                warnings.append(f"Unresolved placeholders: {', '.join(unresolved)}")
        
            if not is_valid:
                return {
                    "isValid": False,
                    "validationErrors": errors,
                    "warnings": warnings,
                    "analysis": None,
                    "recommendations": None,
                    "crdGenerated": False,
                    "kubernetesVersion": request.get("k8sVersion"),
                    "kubernetesManifests": None,
                    "generatedFiles": None,
                    "k8sValidation": None,
                    "generationMethod": None
                }

            # Detect K8s version
            k8s_version = request.k8sVersion or "latest"
            if k8s_version == "latest":
                k8s_version = KubernetesVersionDetector.detect_from_cluster()
            
            analysis_result = None

            # LLM Analysis
            if LLMAnalyzer:
                try:
                    llmanalyzer= LLMAnalyzer()
                    analysis_result = llmanalyzer.analyze_manifest(manifest, k8s_version)
                    warnings.append(f"LLM Analysis: {analysis_result.get('analysis')}")
                except Exception as e:
                    warnings.append(f"LLM analysis failed: {str(e)}")
            YAMLWriterService.write_manifests({})
            generator = KubernetesManifestGenerator(k8s_version, LLMAnalyzer)
            k8s_manifests = generator.generate_manifests(
                manifest,
                repourl=request.get("repourl")
            )
            
            k8s_validation = None


            if LLMAnalyzer:
                try:
                    llmanalyzer = LLMAnalyzer()
                    k8s_validation = llmanalyzer.validate_k8s_resources(k8s_manifests, k8s_version)
                    
                    if k8s_validation.get("critical_issues"):
                        warnings.extend([f"K8s Critical: {issue}" for issue in k8s_validation["critical_issues"]])
                    if k8s_validation.get("warnings"):
                        warnings.extend([f"K8s: {warn}" for warn in k8s_validation["warnings"]])
                    
                    print(f"K8s validation: {'Deployable' if k8s_validation.get('is_deployable') else 'Issues found'}")
                except Exception as e:
                    print(f"K8s validation failed: {str(e)}")
                    warnings.append(f"K8s validation failed: {str(e)}")
            
            generated_files = []
            try:
                yaml_writer = YAMLWriterService()
                generated_files = yaml_writer.write_manifests(k8s_manifests)
                print(f"Generated {len(generated_files)} YAML files")
            except Exception as e:
                print(f"Failed to write YAML files: {str(e)}")
                warnings.append(f"Failed to write YAML files: {str(e)}")

            scm_details = await fetch_scm_config()
            scm = scm_details[0]
            token_name = scm.token_name
            project_url = request.get('repourl').split('//')
            git.Git("/app").clone(
                project_url[0] + "//root:" + token_name.strip() + "@" + project_url[1],
                branch=request.get('branchName')
            )
            repo_name = request.get('repourl').rstrip("/").split("/")[-1]
            os.chdir("/app/"+ repo_name)
            shutil.move(file_path, "/app/"+ repo_name)
            cmd = [
                "git init",
                'git config user.name "root"',
                'git config user.email "root@example.com"',
                "git add --all",'git commit -m "k8s_manifest files"',f"git push -uf origin {request.get('branchName')}"]
            for command in cmd:
                result = os.system(command)
                print(result)
            file_path = Path("/app/"+repo_name)
            if file_path.exists():
                shutil.rmtree(file_path)
            return {
                "isValid": True,
                "validationErrors": None,
                "warnings": warnings if warnings else None,
                "analysis": analysis_result.get("analysis") if analysis_result else None,
                "recommendations": analysis_result.get("recommendations") if analysis_result else None,
                "crdGenerated": True,
                "kubernetesVersion": k8s_version,
                "kubernetesManifests": k8s_manifests,
                "generatedFiles": generated_files,
                "k8sValidation": k8s_validation,
                "generationMethod": k8s_manifests.get(
                    "metadata", {}
                ).get("generation_method", "unknown")
            }

        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Manifest generation error: {str(e)}")

