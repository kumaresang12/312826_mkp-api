import json
import yaml
from services.placeholderService import PlaceholderService
from services.validatorService import AgentManifestValidator
from services.llmService import LLMAnalyzer
from services.generatorService import KubernetesManifestGenerator
from services.yamlWriterService import YAMLWriterService
from services.analysisWriterService import AnalysisWriter

class ManifestService:
    async def process_manifest(
        self,
        file,
        k8s_version,
        analyze,
        output_manifest_analysis,
        replace_placeholders,
        repo_url=None
    ):
        analyze_bool = analyze.strip().lower() == "true"
        output_manifest_analysis_bool = output_manifest_analysis.strip().lower() == "true"
        replace_placeholders_bool = replace_placeholders.strip().lower() == "true"
        
        if isinstance(file, dict):
            manifest = file
            format_type = "json"
            filename = "input.json"
        else:
            content = await file.read()
            content_str = content.decode('utf-8')
            filename = file.filename

            if file.filename.endswith('.yaml') or file.filename.endswith('.yml'):
                manifest = yaml.safe_load(content_str)
                format_type = "yaml"
            else:
                manifest = json.loads(content_str)
                format_type = "json"
        
        unresolved = []
        if replace_placeholders_bool:
            manifest, unresolved = PlaceholderService.resolve(manifest)
        
        is_valid, errors, warnings = AgentManifestValidator.validate(manifest)
        
        if unresolved:
            warnings.extend([f"Unresolved placeholder: {p}" for p in unresolved])
        
        if not is_valid:
            return {
                "is_valid": False,
                "validation_errors": errors,
                "warnings": warnings,
                "filename": filename
            }
        
        result = {
            "is_valid": True,
            "validation_errors": None,
            "warnings": warnings if warnings else None,
            "filename": filename,
            "format": format_type,
            "kubernetes_version": k8s_version
        }
        
        analysis_result = None
        if analyze_bool and LLMAnalyzer:
            try:
                llmanalyzer = LLMAnalyzer()
                analysis_result = llmanalyzer.analyze_manifest(manifest, k8s_version)
                result["analysis"] = analysis_result.get("analysis")
                result["recommendations"] = analysis_result.get("recommendations")
            except Exception as e:
                result["analysis_error"] = str(e)
        
        if output_manifest_analysis_bool:
            try:
                generator = KubernetesManifestGenerator(k8s_version, LLMAnalyzer)
                k8s_manifests = generator.generate_manifests(manifest)
                result["manifests_generated"] = True
                result["kubernetes_manifests"] = k8s_manifests
                result["generation_method"] = k8s_manifests.get("metadata", {}).get("generation_method", "unknown")
                
                verification = k8s_manifests.get("manifests", {}).pop("_verification", None)
                if verification:
                    result["value_verification"] = verification
                    if verification.get("corrections_made"):
                        warnings.extend([f"Auto-corrected: {c}" for c in verification["corrections_made"]])
                
                if LLMAnalyzer:
                    try:
                        print("Performing detailed LLM validation of K8s resources...")
                        llmanalyzer = LLMAnalyzer()
                        k8s_validation = llmanalyzer.validate_k8s_resources_detailed(
                            k8s_manifests, 
                            manifest,
                            k8s_version
                        )
                        result["k8s_validation"] = k8s_validation
                        
                        if not k8s_validation.get("is_valid"):
                            warnings.append("K8s validation found issues")
            
                        if k8s_validation.get("critical_issues"):
                            warnings.extend([f"K8s Critical: {issue}" for issue in k8s_validation["critical_issues"]])
            
                        if k8s_validation.get("warnings"):
                            warnings.extend([f"K8s: {warn}" for warn in k8s_validation["warnings"]])
            
                        value_sub = k8s_validation.get("deployment_score", {})
                        if not all([
                            value_sub.get("image_correct"),
                            value_sub.get("port_correct"),
                            value_sub.get("health_route_correct"),
                            value_sub.get("agent_name_correct")
                        ]):
                            print(f"Value substitution issues detected")
                            if value_sub.get("details"):
                                print(f"   Details: {value_sub['details']}")
                        else:
                            print("All values correctly substituted (LLM verified)")
                        
                        score = k8s_validation.get("deployment_score", 0)
                        print(f"Deployment Score: {score}/100")
                        
                    except Exception as e:
                        print(f"Detailed K8s validation failed: {str(e)}")
                        warnings.append(f"K8s validation error: {str(e)}")
        
                generated_files = []
                try:
                    yaml_writer = YAMLWriterService()
                    generated_files = yaml_writer.write_manifests(k8s_manifests)
                    result["generated_files"] = generated_files
                    print(f"Generated {len(generated_files)} YAML files using {result['generation_method']}")
                except Exception as e:
                    print(f"Failed to write YAML files: {str(e)}")
                    result["file_write_error"] = str(e)
                
                if analysis_result:
                    try:
                        agent_name = manifest.get("metadata", {}).get("name", "unknown-agent")
                        
                        analysis_data = {
                            "is_valid": True,
                            "validation_errors": None,
                            "warnings": warnings if warnings else [],
                            "analysis": analysis_result.get("analysis"),
                            "recommendations": analysis_result.get("recommendations"),
                            "kubernetes_version": k8s_version,
                            "generated_files": generated_files
                        }
                        
                        analysis_writer = AnalysisWriter()
                        analysis_file = analysis_writer.write_analysis_json(analysis_data, agent_name)
                        generated_files.append(analysis_file)
                        result["generated_files"] = generated_files
                        result["analysis_file"] = analysis_file
                        print(f"Generated text analysis file")
                    except Exception as e:
                        print(f"Failed to write analysis file: {str(e)}")
                        result["analysis_file_error"] = str(e)
                
            except Exception as e:
                result["manifest_error"] = str(e)
        
        result["warnings"] = warnings if warnings else None
        
        return result
