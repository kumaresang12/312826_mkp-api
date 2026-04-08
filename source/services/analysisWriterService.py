import yaml
from pathlib import Path
from typing import Dict, Any, List, Optional
from datetime import datetime


class AnalysisWriter:
    """Handles writing analysis results to formatted text files"""
    
    @staticmethod
    def write_analysis_json(
        analysis_data: Dict[str, Any],
        agent_name: str,
        output_dir: str = "k8s_manifests"
    ) -> str:
        """
        Write comprehensive analysis results to a formatted text file
        
        Creates a structured report containing validation results, LLM analysis,
        warnings, and recommendations for the agent manifest.
        
        Args:
            analysis_data: Dictionary containing complete analysis results
            agent_name: Name of the agent being analyzed
            output_dir: Directory path for output file
            
        Returns:
            str: Path to generated text analysis file
            
        Raises:
            IOError: If file write operation fails
        """
        try:
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)
            
            timestamp = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
            filename = f"{agent_name}-analysis-{timestamp}.txt"
            filepath = output_path / filename
            
            formatted_sections = []
            
            # Build metadata section
            metadata_section = "=" * 80 + "\n"
            metadata_section += "AGENT MANIFEST ANALYSIS REPORT\n"
            metadata_section += "=" * 80 + "\n\n"
            metadata_section += f"Agent Name: {agent_name}\n"
            metadata_section += f"Analysis Date: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')} UTC\n"
            metadata_section += f"Kubernetes Version: {analysis_data.get('kubernetes_version', 'N/A')}\n"
            metadata_section += f"Platform: Agent Image Contribution Platform v2.0\n"
            formatted_sections.append(metadata_section)
            
            # Build summary section
            validation_errors = analysis_data.get('validation_errors') or []
            warnings = analysis_data.get('warnings') or []
            recommendations = analysis_data.get('recommendations') or []
            
            summary_section = "\n" + "=" * 80 + "\n"
            summary_section += "SUMMARY\n"
            summary_section += "=" * 80 + "\n\n"
            summary_section += f"Validation Status: {'PASSED' if analysis_data.get('is_valid', False) else 'FAILED'}\n"
            summary_section += f"Error Count: {len(validation_errors)}\n"
            summary_section += f"Warning Count: {len(warnings)}\n"
            summary_section += f"Recommendations: {len(recommendations)}\n"
            summary_section += f"LLM Analysis Available: {'Yes' if analysis_data.get('analysis') else 'No'}\n"
            formatted_sections.append(summary_section)
            
            # Build validation section
            validation_section = "\n" + "=" * 80 + "\n"
            validation_section += "VALIDATION RESULTS\n"
            validation_section += "=" * 80 + "\n\n"
            
            if validation_errors:
                validation_section += "ERRORS:\n"
                validation_section += "-" * 80 + "\n"
                for idx, error in enumerate(validation_errors, 1):
                    validation_section += f"{idx}. {error}\n"
                validation_section += "\n"
            else:
                validation_section += "No validation errors found.\n\n"
            
            if warnings:
                validation_section += "WARNINGS:\n"
                validation_section += "-" * 80 + "\n"
                for idx, warning in enumerate(warnings, 1):
                    validation_section += f"{idx}. {warning}\n"
                validation_section += "\n"
            else:
                validation_section += "No warnings found.\n\n"
            
            formatted_sections.append(validation_section)
            
            # Build detailed analysis section
            if analysis_data.get('analysis'):
                analysis_section = "\n" + "=" * 80 + "\n"
                analysis_section += "DETAILED LLM ANALYSIS\n"
                analysis_section += "=" * 80 + "\n\n"
                analysis_section += analysis_data['analysis'] + "\n"
                formatted_sections.append(analysis_section)
            
            # Build recommendations section
            if recommendations:
                recommendations_section = "\n" + "=" * 80 + "\n"
                recommendations_section += "RECOMMENDATIONS\n"
                recommendations_section += "=" * 80 + "\n\n"
                for idx, rec in enumerate(recommendations, 1):
                    recommendations_section += f"{idx}. {rec}\n\n"
                formatted_sections.append(recommendations_section)
            
            formatted_output = "".join(formatted_sections)
            
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(formatted_output)
            
            print(f"Generated text analysis file: {filename}")
            return str(filepath)
            
        except Exception as e:
            print(f"Failed to write text analysis file: {str(e)}")
            raise IOError(f"Failed to write text analysis file: {str(e)}")

