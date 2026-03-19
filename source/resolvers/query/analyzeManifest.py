import os
import json
import yaml
import re
from typing import Dict, Any, Optional, Union, List
from enum import Enum
from pathlib import Path
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError, field_validator
from openai import AzureOpenAI
from dotenv import load_dotenv
import uvicorn
from datetime import datetime
import logging
from schemas.graphql.validateManifestSchema import ManifestAnalysisResponse
from services.validatorService import AgentManifestValidator
from services.llmService import LLMAnalyzer
from services.placeholderService import PlaceholderService


# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Load environment variables
if(os.path.exists(".env")):
    load_dotenv()




class ManifestFormat(str, Enum):
    """Supported manifest formats"""
    JSON = "json"
    YAML = "yaml"


# ONLY MADE CHANGES HERE
async def analyze_manifest(root, info, file, format= ManifestFormat.JSON, k8s_version: Optional[str] = "latest", replace_placeholders: Optional[bool] = True):
    try:
        content = await file.read()
        if format == ManifestFormat.YAML:
            manifest = yaml.safe_load(content)
        else:
            manifest = json.loads(content)
        
        
        unresolved = []
        if replace_placeholders:
            manifest, unresolved = PlaceholderService.resolve(manifest)
        
        is_valid, errors, warnings = AgentManifestValidator.validate(manifest)
        
        if unresolved:
            warnings.extend([f"Unresolved placeholder: {p}" for p in unresolved])
        
        if not is_valid:
            return ManifestAnalysisResponse(
                is_valid=False,
                validation_errors=errors,
                warnings=warnings if warnings else None,
                crd_generated=False,
                kubernetes_version=k8s_version
            )
        
        try:
            llm_analyzer = LLMAnalyzer()
        except Exception as e:
            print(f"Warning: LLM Analyzer not initialized: {e}")
            llm_analyzer = None
    
        analysis_result = None
        if llm_analyzer:
            try:
                analysis_result = llm_analyzer.analyze_manifest(
                    manifest, 
                    k8s_version or "latest"
                )
            except Exception as e:
                warnings.append(f"LLM analysis failed: {str(e)}")
        
        return ManifestAnalysisResponse(
            is_valid=True,
            validation_errors=None,
            warnings=warnings if warnings else None,
            analysis=analysis_result.get("analysis") if analysis_result else "LLM analysis not available",
            recommendations=analysis_result.get("recommendations") if analysis_result else None,
            crd_generated=False,
            kubernetes_version=k8s_version
        )
        
    except (json.JSONDecodeError, yaml.YAMLError) as e:
        raise HTTPException(status_code=400, detail=f"Invalid manifest format: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Validation error: {str(e)}")