import json
import os
import re
import shutil
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import graphene
import yaml
from dotenv import load_dotenv
from graphene import Mutation, NonNull, String
from connector.database.postgresConnector import get_db_pool, DBConnectionError
from graphene import Int

from schemas.graphql.validatePluginSchema import (
    PluginComponentItem,
    PluginValidationItem,
    ValidatePluginOutputSchema,
)
from services.auth.contibution_roles import ADMIN, CONTRIBUTOR
from services.auth.contribution_authorization import require_roles_with_response
from services.contributeService import get_scm_config_from_app_config, update_plugin_status, update_data_object_store, fetch_plugin_details, fetch_from_object_store
from services.mcpService import clone_repo

from resolvers.mutation.validateSkillContribution import _print_validation_error


if os.path.exists(".env"):
    load_dotenv()


def _section_result(name: str, passed: bool, message: str) -> Dict[str, Any]:
    return {
        "section": name,
        "status": "passed" if passed else "failed",
        "message": message,
    }


def _read_json_file(path: Path) -> tuple[bool, Any, str]:
    try:
        content = path.read_text(encoding="utf-8")
        parsed = json.loads(content)
        return True, parsed, "Valid JSON"
    except Exception as exc:
        return False, None, str(exc)


def _validate_frontmatter(text: str) -> tuple[bool, Dict[str, Any] | None, str]:
    match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        return False, None, "YAML frontmatter is missing"

    block = match.group(1)
    try:
        parsed = yaml.safe_load(block)
    except Exception as exc:
        return False, None, f"Invalid YAML frontmatter: {str(exc)}"

    if not isinstance(parsed, dict):
        return False, None, "Frontmatter must be a YAML object"

    return True, parsed, "Valid frontmatter"


def _resolve_plugin_root(workspace: Path) -> Path:
    workspace_entries = [entry for entry in workspace.iterdir() if entry.name != "__MACOSX"]
    return workspace_entries[0] if len(workspace_entries) == 1 and workspace_entries[0].is_dir() else workspace


_KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _is_kebab_case(value: str, allow_dots: bool = False) -> bool:
    if allow_dots:
        return all(_KEBAB_CASE_RE.match(part) for part in value.split(".") if part != "") and bool(value)
    return bool(_KEBAB_CASE_RE.match(value))


def _first_existing_file(base: Path, candidates: List[str]) -> Path | None:
    for name in candidates:
        candidate = base / name
        if candidate.is_file():
            return candidate
    return None


def _validate_plugin_repository(workspace: Path, platform: str = "claude") -> Dict[str, Any]:
    normalized_platform = (platform or "claude").strip().lower()
    if normalized_platform == "copilot":
        return _validate_copilot_plugin_repository(workspace)
    return _validate_claude_plugin_repository(workspace)


def _validate_claude_plugin_repository(workspace: Path) -> Dict[str, Any]:
    failures: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    sections: List[Dict[str, str]] = []

    plugin_root = _resolve_plugin_root(workspace)

    plugin_dir = plugin_root / ".claude-plugin"
    plugin_json = plugin_dir / "plugin.json"
    skills_dir = plugin_root / "skills"
    agents_dir = plugin_root / "agents"
    hooks_dir = plugin_root / "hooks"
    commands_dir = plugin_root / "commands"
    monitors_dir = plugin_root / "monitors"
    mcp_file = plugin_root / ".mcp.json"
    lsp_file = plugin_root / ".lsp.json"

    component_details: Dict[str, List[str]] = {}

    def collect_files(directory: Path, exts: set[str] | None = None) -> List[str]:
        if not directory.exists() or not directory.is_dir():
            return []
        files = []
        for p in directory.rglob("*"):
            if not p.is_file():
                continue
            if exts is not None and p.suffix.lower() not in exts:
                continue
            files.append(str(p.relative_to(directory)))
        return sorted(files)

    if skills_dir.exists() and skills_dir.is_dir():
        skills = [p.name for p in skills_dir.iterdir() if p.is_dir()]
        if skills:
            component_details["skills"] = sorted(skills)

    agents = collect_files(agents_dir)
    if agents:
        component_details["agents"] = agents

    if hooks_dir.exists() and hooks_dir.is_dir():
        component_details["hooks"] = collect_files(hooks_dir) or ["hooks/"]

    if commands_dir.exists() and commands_dir.is_dir():
        component_details["commands"] = collect_files(commands_dir) or ["commands/"]

    if monitors_dir.exists() and monitors_dir.is_dir():
        component_details["monitors"] = collect_files(monitors_dir) or ["monitors/"]

    if mcp_file.exists() and mcp_file.is_file():
        ok, parsed_mcp, _ = _read_json_file(mcp_file)
        if ok and isinstance(parsed_mcp, dict) and isinstance(parsed_mcp.get("mcpServers"), dict):
            component_details["mcp_config"] = sorted(parsed_mcp["mcpServers"].keys())
        else:
            component_details["mcp_config"] = [".mcp.json"]

    if lsp_file.exists() and lsp_file.is_file():
        component_details["lsp_config"] = [".lsp.json"]

    if (plugin_root / "SKILL.md").exists() and (plugin_root / "SKILL.md").is_file():
        component_details["root_skill"] = ["SKILL.md"]

    supported_components = list(component_details.keys())

    if supported_components:
        sections.append(_section_result("Plugin Components", True, "Supported plugin components found"))
    else:
        msg = "No supported Claude Code plugin components found"
        failures.append({"section": "Plugin Components", "message": msg})
        sections.append(_section_result("Plugin Components", False, msg))

    structure_issues = []
    if not plugin_root.exists():
        structure_issues.append("Plugin root does not exist")
    if not plugin_dir.exists() or not plugin_dir.is_dir():
        structure_issues.append("Missing .claude-plugin directory")
    if not plugin_json.exists() or not plugin_json.is_file():
        structure_issues.append("Missing .claude-plugin/plugin.json")

    for invalid_dir in ["skills", "agents", "hooks", "commands", "monitors", "bin"]:
        if (plugin_dir / invalid_dir).exists():
            structure_issues.append(f"{invalid_dir}/ must be at plugin root, not inside .claude-plugin")

    for invalid_config in [".mcp.json", ".lsp.json", "settings.json"]:
        if (plugin_dir / invalid_config).exists():
            structure_issues.append(f"{invalid_config} must be at plugin root, not inside .claude-plugin")

    if not structure_issues:
        sections.append(_section_result("Plugin Structure", True, "Plugin directory structure is valid"))
    else:
        msg = "; ".join(structure_issues)
        failures.append({"section": "Plugin Structure", "message": msg})
        sections.append(_section_result("Plugin Structure", False, msg))

    manifest_valid = True
    manifest_issues = []
    manifest_warnings: List[str] = []

    _CLAUDE_KNOWN_FIELDS = {
        "$schema", "name", "displayName", "version", "description", "author",
        "homepage", "repository", "license", "keywords", "defaultEnabled",
        "skills", "commands", "agents", "workflows", "hooks", "mcpServers",
        "outputStyles", "lspServers", "experimental", "userConfig", "channels",
        "dependencies",
    }

    if not plugin_json.exists():
        manifest_valid = False
        manifest_issues.append("Missing .claude-plugin/plugin.json")
    else:
        is_valid_json, parsed_manifest, manifest_message = _read_json_file(plugin_json)
        if not is_valid_json:
            manifest_valid = False
            manifest_issues.append(f"Invalid plugin.json: {manifest_message}")
        elif not isinstance(parsed_manifest, dict):
            manifest_valid = False
            manifest_issues.append("plugin.json must contain a JSON object")
        else:
            # name is the only required field.
            name = parsed_manifest.get("name")
            if not isinstance(name, str) or not name.strip():
                manifest_valid = False
                manifest_issues.append("plugin.json name is required")
            elif not _is_kebab_case(name.strip()):
                manifest_valid = False
                manifest_issues.append("plugin.json name must be kebab-case (lowercase, no spaces)")

            # Optional metadata: validate types/format when present.
            if "description" in parsed_manifest and not isinstance(parsed_manifest.get("description"), str):
                manifest_valid = False
                manifest_issues.append("plugin.json description must be a string")

            version = parsed_manifest.get("version")
            if version is not None and (
                not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+", version.strip())
            ):
                manifest_valid = False
                manifest_issues.append("plugin.json version must be a semantic version string")

            if "keywords" in parsed_manifest and not isinstance(parsed_manifest.get("keywords"), list):
                manifest_valid = False
                manifest_issues.append("plugin.json keywords must be an array")

            author = parsed_manifest.get("author")
            if author is not None and not isinstance(author, dict):
                manifest_valid = False
                manifest_issues.append("plugin.json author must be an object")

            # Unrecognized top-level fields are warnings, not errors.
            unknown_fields = [k for k in parsed_manifest.keys() if k not in _CLAUDE_KNOWN_FIELDS]
            if unknown_fields:
                manifest_warnings.append(
                    f"plugin.json has unrecognized fields: {', '.join(sorted(unknown_fields))}"
                )

    if manifest_valid:
        sections.append(_section_result("Manifest", True, "Manifest is valid"))
        for warn_text in manifest_warnings:
            warnings.append({"section": "Manifest", "message": warn_text})
            sections.append({"section": "Manifest", "status": "warning", "message": warn_text})
    else:
        msg = "; ".join(manifest_issues)
        failures.append({"section": "Manifest", "message": msg})
        sections.append(_section_result("Manifest", False, msg))

    agents_valid = True
    agents_issues = []

    if agents_dir.exists() and agents_dir.is_dir():
        agent_files = [
            p for p in agents_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in {".md", ".txt", ".yaml", ".yml", ".json"}
        ]

        if not agent_files:
            agents_valid = False
            agents_issues.append("agents directory exists but no agent definition files were found")
        else:
            for agent_file in agent_files:
                rel_name = str(agent_file.relative_to(plugin_root))
                try:
                    text = agent_file.read_text(encoding="utf-8")
                except Exception as exc:
                    agents_valid = False
                    agents_issues.append(f"{rel_name}: unable to read file ({str(exc)})")
                    continue

                if agent_file.suffix.lower() == ".json":
                    ok, parsed_json, err = _read_json_file(agent_file)
                    if not ok or not isinstance(parsed_json, dict):
                        agents_valid = False
                        agents_issues.append(f"{rel_name}: invalid JSON agent definition ({err})")
                    elif not any(k in parsed_json for k in ["name", "description"]):
                        agents_valid = False
                        agents_issues.append(f"{rel_name}: missing required metadata (name/description)")
                    continue

                if agent_file.suffix.lower() in {".yaml", ".yml"}:
                    try:
                        parsed_yaml = yaml.safe_load(text)
                    except Exception as exc:
                        agents_valid = False
                        agents_issues.append(f"{rel_name}: invalid YAML ({str(exc)})")
                        continue
                    if not isinstance(parsed_yaml, dict):
                        agents_valid = False
                        agents_issues.append(f"{rel_name}: YAML agent definition must be an object")
                    elif not any(k in parsed_yaml for k in ["name", "description"]):
                        agents_valid = False
                        agents_issues.append(f"{rel_name}: missing required metadata (name/description)")
                    continue

                fm_valid, fm_data, fm_msg = _validate_frontmatter(text)
                if not fm_valid:
                    agents_valid = False
                    agents_issues.append(f"{rel_name}: {fm_msg}")
                    continue

                if not (isinstance(fm_data, dict) and any(k in fm_data for k in ["name", "description"])):
                    agents_valid = False
                    agents_issues.append(f"{rel_name}: missing required metadata (name/description)")
                    continue

                # Plugin agents cannot ship hooks, mcpServers, or permissionMode.
                disallowed = [k for k in ("hooks", "mcpServers", "permissionMode") if k in fm_data]
                if disallowed:
                    agents_valid = False
                    agents_issues.append(
                        f"{rel_name}: unsupported frontmatter for plugin agents: {', '.join(disallowed)}"
                    )

                # The only valid isolation value is "worktree".
                if "isolation" in fm_data and fm_data.get("isolation") != "worktree":
                    agents_valid = False
                    agents_issues.append(f"{rel_name}: isolation must be \"worktree\"")

    if agents_valid:
        sections.append(_section_result("Agents", True, "Agents validation passed"))
    else:
        msg = "; ".join(agents_issues)
        failures.append({"section": "Agents", "message": msg})
        sections.append(_section_result("Agents", False, msg))

    skills_valid = True
    skills_issues = []

    if skills_dir.exists() and skills_dir.is_dir():
        for item in skills_dir.iterdir():
            if not item.is_dir():
                continue
            skill_md = item / "SKILL.md"
            if not skill_md.exists():
                skills_valid = False
                skills_issues.append(f"{item.name}: missing SKILL.md")
                continue

            try:
                text = skill_md.read_text(encoding="utf-8")
            except Exception as exc:
                skills_valid = False
                skills_issues.append(f"{item.name}: unable to read SKILL.md ({str(exc)})")
                continue

            fm_valid, fm_data, fm_msg = _validate_frontmatter(text)
            if not fm_valid:
                skills_valid = False
                skills_issues.append(f"{item.name}: {fm_msg}")
                continue

            description = fm_data.get("description") if isinstance(fm_data, dict) else None
            if not isinstance(description, str) or not description.strip():
                skills_valid = False
                skills_issues.append(f"{item.name}: missing description in frontmatter")

    if skills_valid:
        sections.append(_section_result("Skills", True, "Skills validation passed"))
    else:
        msg = "; ".join(skills_issues)
        failures.append({"section": "Skills", "message": msg})
        sections.append(_section_result("Skills", False, msg))

    config_issues = []

    hooks_file = hooks_dir / "hooks.json"
    if hooks_file.exists() and hooks_file.is_file():
        ok, _, err = _read_json_file(hooks_file)
        if not ok:
            config_issues.append(f"hooks/hooks.json invalid JSON: {err}")

    monitors_file = monitors_dir / "monitors.json"
    if monitors_file.exists() and monitors_file.is_file():
        ok, parsed_monitors, err = _read_json_file(monitors_file)
        if not ok:
            config_issues.append(f"monitors/monitors.json invalid JSON: {err}")
        elif not isinstance(parsed_monitors, list):
            config_issues.append("monitors/monitors.json must be a JSON array")
        else:
            for idx, entry in enumerate(parsed_monitors):
                if not isinstance(entry, dict) or not all(k in entry for k in ("name", "command", "description")):
                    config_issues.append(
                        f"monitors/monitors.json entry {idx} missing required fields (name, command, description)"
                    )

    for config_name in [".mcp.json", "settings.json"]:
        config_path = plugin_root / config_name
        if config_path.exists() and config_path.is_file():
            ok, _, err = _read_json_file(config_path)
            if not ok:
                config_issues.append(f"{config_name} invalid JSON: {err}")

    # LSP servers require command and extensionToLanguage per server.
    if lsp_file.exists() and lsp_file.is_file():
        ok, parsed_lsp, err = _read_json_file(lsp_file)
        if not ok:
            config_issues.append(f".lsp.json invalid JSON: {err}")
        elif not isinstance(parsed_lsp, dict):
            config_issues.append(".lsp.json must contain a JSON object mapping server names to configs")
        else:
            for server_name, server_cfg in parsed_lsp.items():
                if not isinstance(server_cfg, dict):
                    config_issues.append(f".lsp.json server '{server_name}' must be an object")
                    continue
                if not server_cfg.get("command"):
                    config_issues.append(f".lsp.json server '{server_name}' is missing required 'command'")
                if not isinstance(server_cfg.get("extensionToLanguage"), dict):
                    config_issues.append(
                        f".lsp.json server '{server_name}' is missing required 'extensionToLanguage'"
                    )

    if config_issues:
        msg = "; ".join(config_issues)
        failures.append({"section": "Configuration", "message": msg})
        sections.append(_section_result("Configuration", False, msg))
    else:
        sections.append(_section_result("Configuration", True, "Configuration validation passed"))

    readme_file = plugin_root / "README.md"
    if readme_file.exists() and readme_file.is_file():
        sections.append(_section_result("Documentation", True, "README.md exists"))
    else:
        warn_msg = "README.md does not exist"
        warnings.append({"section": "Documentation", "message": warn_msg})
        sections.append({"section": "Documentation", "status": "warning", "message": warn_msg})

    final_result = "READY" if len(failures) == 0 else "NOT READY"
    components = [
        {
            "component": name,
            "items": items,
        }
        for name, items in sorted(component_details.items(), key=lambda x: x[0])
    ]

    return {
        "result": final_result,
        "components": components,
        "sections": sections,
        "failures": failures,
        "warnings": warnings,
    }


def _validate_copilot_plugin_repository(workspace: Path) -> Dict[str, Any]:
    def section_result(name: str, passed: bool, message: str) -> Dict[str, Any]:
        return {
            "section": name,
            "status": "passed" if passed else "failed",
            "message": message,
        }

    def read_json_file(path: Path) -> tuple[bool, Any, str]:
        try:
            content = path.read_text(encoding="utf-8")
            parsed = json.loads(content)
            return True, parsed, "Valid JSON"
        except Exception as exc:
            return False, None, str(exc)

    def validate_frontmatter(text: str) -> tuple[bool, Dict[str, Any] | None, str]:
        match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
        if not match:
            return False, None, "YAML frontmatter is missing"

        block = match.group(1)
        try:
            parsed = yaml.safe_load(block)
        except Exception as exc:
            return False, None, f"Invalid YAML frontmatter: {str(exc)}"

        if not isinstance(parsed, dict):
            return False, None, "Frontmatter must be a YAML object"

        return True, parsed, "Valid frontmatter"

    failures: List[Dict[str, str]] = []
    warnings: List[Dict[str, str]] = []
    sections: List[Dict[str, str]] = []

    workspace_entries = [entry for entry in workspace.iterdir() if entry.name != "__MACOSX"]
    plugin_root = workspace_entries[0] if len(workspace_entries) == 1 and workspace_entries[0].is_dir() else workspace

    # Manifest lookup order per the Copilot CLI plugin reference.
    plugin_json = _first_existing_file(
        plugin_root,
        [
            ".plugin/plugin.json",
            "plugin.json",
            ".github/plugin/plugin.json",
            ".claude-plugin/plugin.json",
        ],
    )
    marketplace_json = _first_existing_file(
        plugin_root,
        [
            "marketplace.json",
            ".plugin/marketplace.json",
            ".github/plugin/marketplace.json",
            ".claude-plugin/marketplace.json",
        ],
    )
    manifest_file = plugin_json or marketplace_json

    # Support both single-plugin repos (components at root) and marketplace
    # repos where each plugin lives under plugins/<name>/.
    plugin_bases = [plugin_root]
    plugins_container = plugin_root / "plugins"
    if plugins_container.exists() and plugins_container.is_dir():
        plugin_bases.extend(p for p in plugins_container.iterdir() if p.is_dir())

    agent_dirs = [base / "agents" for base in plugin_bases if (base / "agents").is_dir()]
    skill_dirs = [base / "skills" for base in plugin_bases if (base / "skills").is_dir()]
    mcp_files = [
        mcp
        for base in plugin_bases
        for mcp in (base / ".mcp.json", base / ".github" / "mcp.json")
        if mcp.is_file()
    ]

    component_details: Dict[str, List[str]] = {}

    # Copilot agents are defined in *.agent.md files.
    agents: List[str] = []
    for agents_dir in agent_dirs:
        agents.extend(
            str(p.relative_to(plugin_root))
            for p in agents_dir.rglob("*.agent.md")
            if p.is_file()
        )
    if agents:
        component_details["agents"] = sorted(agents)

    skills: List[str] = []
    for skills_dir in skill_dirs:
        skills.extend(p.name for p in skills_dir.iterdir() if p.is_dir())
    if skills:
        component_details["skills"] = sorted(skills)

    mcp_server_names: List[str] = []
    for mcp_path in mcp_files:
        ok, parsed_mcp, _ = read_json_file(mcp_path)
        if ok and isinstance(parsed_mcp, dict):
            servers = parsed_mcp.get("mcpServers")
            if isinstance(servers, dict):
                mcp_server_names.extend(servers.keys())
    if mcp_server_names:
        component_details["mcp_config"] = sorted(set(mcp_server_names))

    supported_components = list(component_details.keys())

    if supported_components:
        sections.append(section_result("Plugin Components", True, "Supported Copilot plugin components found"))
    else:
        msg = "No supported Copilot plugin components found"
        failures.append({"section": "Plugin Components", "message": msg})
        sections.append(section_result("Plugin Components", False, msg))

    structure_issues = []
    if not plugin_root.exists():
        structure_issues.append("Plugin root does not exist")
    if not supported_components:
        structure_issues.append("Plugin must contain at least skills, agents, or an MCP configuration")

    if not structure_issues:
        sections.append(section_result("Plugin Structure", True, "Plugin directory structure is valid"))
    else:
        msg = "; ".join(structure_issues)
        failures.append({"section": "Plugin Structure", "message": msg})
        sections.append(section_result("Plugin Structure", False, msg))

    manifest_valid = True
    manifest_issues = []

    if manifest_file is None:
        warn_msg = (
            "No plugin manifest found at .plugin/, root, .github/plugin/, or .claude-plugin/ "
            "(plugin.json or marketplace.json)"
        )
        warnings.append({"section": "Manifest", "message": warn_msg})
        sections.append({"section": "Manifest", "status": "warning", "message": warn_msg})
    else:
        is_marketplace = plugin_json is None and marketplace_json is not None
        is_valid_json, parsed_manifest, manifest_message = read_json_file(manifest_file)
        if not is_valid_json:
            manifest_valid = False
            manifest_issues.append(f"Invalid {manifest_file.name}: {manifest_message}")
        elif not isinstance(parsed_manifest, dict):
            manifest_valid = False
            manifest_issues.append(f"{manifest_file.name} must contain a JSON object")
        else:
            # name is required, kebab-case (dots allowed for Open Plugin Spec), max 64 chars.
            allow_dots = bool(parsed_manifest.get("$schema"))
            name = parsed_manifest.get("name")
            if not isinstance(name, str) or not name.strip():
                manifest_valid = False
                manifest_issues.append(f"{manifest_file.name} name is required")
            else:
                name_val = name.strip()
                if len(name_val) > 64:
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} name must be at most 64 characters")
                if not _is_kebab_case(name_val, allow_dots=allow_dots):
                    manifest_valid = False
                    manifest_issues.append(
                        f"{manifest_file.name} name must be kebab-case (letters, numbers, hyphens)"
                    )

            metadata = parsed_manifest.get("metadata") if isinstance(parsed_manifest.get("metadata"), dict) else {}
            description = parsed_manifest.get("description") or metadata.get("description")
            if description is not None:
                if not isinstance(description, str):
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} description must be a string")
                elif len(description) > 1024:
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} description must be at most 1024 characters")

            version = parsed_manifest.get("version")
            if version is not None and (
                not isinstance(version, str) or not re.match(r"^\d+\.\d+\.\d+", version.strip())
            ):
                manifest_valid = False
                manifest_issues.append(f"{manifest_file.name} version must be a semantic version string")

            author = parsed_manifest.get("author")
            if author is not None:
                if not isinstance(author, dict):
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} author must be an object")
                elif not author.get("name"):
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} author.name is required when author is set")

            for arr_field in ("keywords", "tags"):
                if arr_field in parsed_manifest and not isinstance(parsed_manifest.get(arr_field), list):
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} {arr_field} must be an array")

            # Marketplace manifests must declare owner and a plugins array.
            if is_marketplace:
                owner = parsed_manifest.get("owner")
                if not isinstance(owner, dict) or not owner.get("name"):
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} owner with a name is required")
                plugins_list = parsed_manifest.get("plugins")
                if not isinstance(plugins_list, list) or not plugins_list:
                    manifest_valid = False
                    manifest_issues.append(f"{manifest_file.name} must contain a non-empty plugins array")
                else:
                    for idx, entry in enumerate(plugins_list):
                        if not isinstance(entry, dict):
                            manifest_valid = False
                            manifest_issues.append(f"{manifest_file.name} plugins[{idx}] must be an object")
                            continue
                        if not entry.get("name"):
                            manifest_valid = False
                            manifest_issues.append(f"{manifest_file.name} plugins[{idx}] name is required")
                        if not entry.get("source"):
                            manifest_valid = False
                            manifest_issues.append(f"{manifest_file.name} plugins[{idx}] source is required")
                        entry_source = entry.get("source")
                        entry_sha = entry_source.get("sha") if isinstance(entry_source, dict) else None
                        if entry_sha is not None and not re.fullmatch(r"[0-9a-fA-F]{40}", str(entry_sha)):
                            manifest_valid = False
                            manifest_issues.append(
                                f"{manifest_file.name} plugins[{idx}] source.sha must be a full 40-character commit SHA"
                            )

        if manifest_valid and not manifest_issues:
            sections.append(section_result("Manifest", True, "Manifest is valid"))
        else:
            msg = "; ".join(manifest_issues)
            failures.append({"section": "Manifest", "message": msg})
            sections.append(section_result("Manifest", False, msg))

    agents_valid = True
    agents_issues = []

    for agents_dir in agent_dirs:
        agent_files = [p for p in agents_dir.rglob("*.agent.md") if p.is_file()]
        if not agent_files:
            agents_valid = False
            agents_issues.append(f"{agents_dir.relative_to(plugin_root)}: no agent definition (*.agent.md) files were found")
            continue

        for agent_file in agent_files:
            rel_name = str(agent_file.relative_to(plugin_root))
            try:
                text = agent_file.read_text(encoding="utf-8")
            except Exception as exc:
                agents_valid = False
                agents_issues.append(f"{rel_name}: unable to read file ({str(exc)})")
                continue

            fm_valid, fm_data, fm_msg = validate_frontmatter(text)
            if not fm_valid:
                agents_valid = False
                agents_issues.append(f"{rel_name}: {fm_msg}")
                continue

            description = fm_data.get("description") if isinstance(fm_data, dict) else None
            if not isinstance(description, str) or not description.strip():
                agents_valid = False
                agents_issues.append(f"{rel_name}: missing description in frontmatter")

    if agents_valid:
        sections.append(section_result("Agents", True, "Agents validation passed"))
    else:
        msg = "; ".join(agents_issues)
        failures.append({"section": "Agents", "message": msg})
        sections.append(section_result("Agents", False, msg))

    skills_valid = True
    skills_issues = []

    for skills_dir in skill_dirs:
        for item in skills_dir.iterdir():
            if not item.is_dir():
                continue
            skill_md = item / "SKILL.md"
            rel_name = str(item.relative_to(plugin_root))
            if not skill_md.exists():
                skills_valid = False
                skills_issues.append(f"{rel_name}: missing SKILL.md")
                continue

            try:
                text = skill_md.read_text(encoding="utf-8")
            except Exception as exc:
                skills_valid = False
                skills_issues.append(f"{rel_name}: unable to read SKILL.md ({str(exc)})")
                continue

            fm_valid, fm_data, fm_msg = validate_frontmatter(text)
            if not fm_valid:
                skills_valid = False
                skills_issues.append(f"{rel_name}: {fm_msg}")
                continue

            description = fm_data.get("description") if isinstance(fm_data, dict) else None
            if not isinstance(description, str) or not description.strip():
                skills_valid = False
                skills_issues.append(f"{rel_name}: missing description in frontmatter")

    if skills_valid:
        sections.append(section_result("Skills", True, "Skills validation passed"))
    else:
        msg = "; ".join(skills_issues)
        failures.append({"section": "Skills", "message": msg})
        sections.append(section_result("Skills", False, msg))

    config_issues = []

    # Validate MCP configuration files (.mcp.json / .github/mcp.json).
    for mcp_path in mcp_files:
        ok, parsed_mcp, err = read_json_file(mcp_path)
        rel = str(mcp_path.relative_to(plugin_root))
        if not ok:
            config_issues.append(f"{rel} invalid JSON: {err}")
        elif not isinstance(parsed_mcp, dict) or not isinstance(parsed_mcp.get("mcpServers"), dict):
            config_issues.append(f"{rel} must contain an 'mcpServers' object")

    # Validate LSP configuration (Open Plugin Spec: lsp-config/servers.json,
    # lsp.json, or .github/lsp.json).
    for base in plugin_bases:
        lsp_path = _first_existing_file(base, ["lsp-config/servers.json", "lsp.json", ".github/lsp.json"])
        if lsp_path is None:
            continue
        ok, parsed_lsp, err = read_json_file(lsp_path)
        rel = str(lsp_path.relative_to(plugin_root))
        if not ok:
            config_issues.append(f"{rel} invalid JSON: {err}")
            continue
        servers = parsed_lsp.get("lspServers") if isinstance(parsed_lsp, dict) else None
        if not isinstance(servers, dict):
            config_issues.append(f"{rel} must contain an 'lspServers' object")
            continue
        for server_name, server_cfg in servers.items():
            if not isinstance(server_cfg, dict):
                config_issues.append(f"{rel} server '{server_name}' must be an object")
                continue
            if not (server_cfg.get("command") or server_cfg.get("bash") or server_cfg.get("powershell")):
                config_issues.append(
                    f"{rel} server '{server_name}' must define at least one of command/bash/powershell"
                )
            if not isinstance(server_cfg.get("fileExtensions"), dict):
                config_issues.append(f"{rel} server '{server_name}' is missing required 'fileExtensions'")

    # Validate hooks configuration when present.
    for base in plugin_bases:
        hooks_path = _first_existing_file(base, ["hooks.json", "hooks/hooks.json"])
        if hooks_path is None:
            continue
        ok, _, err = read_json_file(hooks_path)
        if not ok:
            config_issues.append(f"{hooks_path.relative_to(plugin_root)} invalid JSON: {err}")

    if config_issues:
        msg = "; ".join(config_issues)
        failures.append({"section": "Configuration", "message": msg})
        sections.append(section_result("Configuration", False, msg))
    else:
        sections.append(section_result("Configuration", True, "Configuration validation passed"))

    readme_file = plugin_root / "README.md"
    if readme_file.exists() and readme_file.is_file():
        sections.append(section_result("Documentation", True, "README.md exists"))
    else:
        warn_msg = "README.md does not exist"
        warnings.append({"section": "Documentation", "message": warn_msg})
        sections.append({"section": "Documentation", "status": "warning", "message": warn_msg})

    final_result = "READY" if len(failures) == 0 else "NOT READY"
    components = [
        {
            "component": name,
            "items": items,
        }
        for name, items in sorted(component_details.items(), key=lambda x: x[0])
    ]

    return {
        "result": final_result,
        "components": components,
        "sections": sections,
        "failures": failures,
        "warnings": warnings,
    }


class ValidatePluginContributionMutation(Mutation):
    class Arguments:
        plugin_id = NonNull(Int)
        repository_url = NonNull(String)
        branch = NonNull(String)
        platform = NonNull(String)

    Output = ValidatePluginOutputSchema

    @require_roles_with_response(ValidatePluginOutputSchema, ADMIN, CONTRIBUTOR)
    async def mutate(self, info, **kwargs):
        temp_dir = None

        try:
            repository_url = (kwargs.get("repository_url") or "").strip()
            branch = (kwargs.get("branch") or "").strip()
            platform = (kwargs.get("platform") or "").strip()
            plugin_id = kwargs.get("plugin_id")
            normalized_platform = platform.lower()
            platform_compatible = normalized_platform in {"claude", "copilot"}
            user = info.context.get("user") if info and info.context else {}
            updated_by = (
                user.get("username")
                or ((user.get("email") or "").split("@")[0] if isinstance(user, dict) else None)
            ) if isinstance(user, dict) else None

            if not platform_compatible:
                return ValidatePluginOutputSchema(
                    status_code=400,
                    status_message="Platform not supported. Supported platforms: claude, copilot",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=False,
                    components=[],
                    failures=[
                        PluginValidationItem(
                            section="Platform",
                            status="failed",
                            message=f"Platform '{platform}' is not supported. Supported platforms: claude, copilot",
                        )
                    ],
                    warnings=[],
                    validation_report=json.dumps([]),
                )

            if not repository_url:
                return ValidatePluginOutputSchema(
                    status_code=400,
                    status_message="repository_url is required",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=False,
                    components=[],
                    failures=[PluginValidationItem(section="Request", status="failed", message="repository_url is required")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            if not branch:
                return ValidatePluginOutputSchema(
                    status_code=400,
                    status_message="branch is required",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=False,
                    components=[],
                    failures=[PluginValidationItem(section="Request", status="failed", message="branch is required")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            db_pool = await get_db_pool()
            if isinstance(db_pool, DBConnectionError):
                raise Exception(str(db_pool.error))

            plugin = await fetch_plugin_details(db_pool, plugin_id)
            if not plugin:
                return ValidatePluginOutputSchema(
                    status_code=404,
                    status_message="Plugin contribution not found",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=platform_compatible,
                    components=[],
                    failures=[PluginValidationItem(section="Request", status="failed", message="Plugin contribution not found")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            plugin_contribution_id = str(plugin.get("contribution_id") or "").strip()
            if not plugin_contribution_id:
                return ValidatePluginOutputSchema(
                    status_code=400,
                    status_message="Plugin contribution_id not found",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=platform_compatible,
                    components=[],
                    failures=[PluginValidationItem(section="Request", status="failed", message="Plugin contribution_id not found")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            scm = await get_scm_config_from_app_config(db_pool)
            token_name = (scm.get("token_name") or "").strip()
            scm_type = scm.get("scm_type")

            if not token_name or not scm_type:
                return ValidatePluginOutputSchema(
                    status_code=500,
                    status_message="SCM configuration not found",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=platform_compatible,
                    components=[],
                    failures=[PluginValidationItem(section="Repository", status="failed", message="SCM configuration not found")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            mcp_servers = {
                "MCP_STORE": {
                    "url": f"{os.getenv('SCM_MCP_URL')}",
                    "transport": "streamable_http",
                }
            }

            temp_dir = Path(tempfile.mkdtemp(prefix="plugin_validation_"))
            plugin_name = plugin.get("name")

            workspace = await clone_repo(
                repo_url=repository_url,
                token=token_name,
                name=plugin_name,
                base_dir=temp_dir,
                contribution_id=plugin_contribution_id,
                branch=branch,
                scm_type=scm_type,
                mcp_servers=mcp_servers,
            )

            validation = _validate_plugin_repository(workspace, normalized_platform)
            final_result = validation.get("result", "NOT READY")
            plugin_status = "validated" if final_result == "READY" else "failed"
            plugin_structure = validation.get("components", [])

            now_iso = datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
            manifest_update = {
                "result": final_result,
                "validated_at": now_iso,
                "validated_by": updated_by or "system",
            }

            manifest_path = f"contribution/plugin/{plugin_contribution_id}/manifest/manifest.json"
            final_manifest = None
            try:
                await update_data_object_store(
                    file_path=manifest_path,
                    file_name="manifest.json",
                    updates={
                        "validation": manifest_update,
                        "plugin_structure": plugin_structure,
                    },
                )

                manifest_raw = await fetch_from_object_store(
                    file_path=manifest_path,
                    file_name="manifest.json",
                )

                final_manifest = manifest_raw
                if isinstance(final_manifest, dict):
                    if "content" in final_manifest:
                        final_manifest = final_manifest["content"]
                    elif "result" in final_manifest and isinstance(final_manifest["result"], (dict, str, list)):
                        final_manifest = final_manifest["result"]

                if isinstance(final_manifest, list) and final_manifest:
                    first_item = final_manifest[0]
                    if isinstance(first_item, dict) and "text" in first_item:
                        final_manifest = first_item["text"]

                if isinstance(final_manifest, str):
                    try:
                        final_manifest = json.loads(final_manifest)
                    except Exception:
                        pass
            except Exception as e:
                return ValidatePluginOutputSchema(
                    status_code=500,
                    status_message=f"Failed to update manifest in object store: {str(e)}",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=platform_compatible,
                    components=[],
                    failures=[PluginValidationItem(section="Repository", status="failed", message=f"Failed to update manifest in object store: {str(e)}")],
                    warnings=[],
                    validation_report=json.dumps(validation.get("sections", [])),
                )

            updated = await update_plugin_status(
                db_pool=db_pool,
                plugin_id=plugin_id,
                status=plugin_status,
                updated_by=updated_by,
            )

            if not updated:
                return ValidatePluginOutputSchema(
                    status_code=500,
                    status_message="Failed to update plugin validation status",
                    result="NOT READY",
                    platform=platform,
                    platform_compatible=platform_compatible,
                    components=[],
                    failures=[PluginValidationItem(section="Repository", status="failed", message="Failed to update plugin validation status")],
                    warnings=[],
                    validation_report=json.dumps({}),
                )

            failures = [
                PluginValidationItem(
                    section=item.get("section"),
                    status="failed",
                    message=item.get("message"),
                )
                for item in validation.get("failures", [])
            ]

            warnings = [
                PluginValidationItem(
                    section=item.get("section"),
                    status="warning",
                    message=item.get("message"),
                )
                for item in validation.get("warnings", [])
            ]

            components = [
                PluginComponentItem(
                    component=item.get("component"),
                    items=item.get("items", []),
                )
                for item in validation.get("components", [])
            ]

            return ValidatePluginOutputSchema(
                status_code=200,
                status_message="Plugin validation completed",
                result=final_result,
                platform=platform,
                platform_compatible=platform_compatible,
                components=components,
                failures=failures,
                warnings=warnings,
                validation_report=json.dumps(validation.get("sections", [])),
            )

        except Exception as e:
            _print_validation_error("plugin validation mutation failed", e)
            return ValidatePluginOutputSchema(
                status_code=500,
                status_message=f"Plugin validation failed: {str(e)}",
                result="NOT READY",
                platform=kwargs.get("platform"),
                platform_compatible=False,
                components=[],
                failures=[PluginValidationItem(section="Repository", status="failed", message=str(e))],
                warnings=[],
                validation_report=json.dumps([]),
            )
        finally:
            if temp_dir and temp_dir.exists():
                shutil.rmtree(temp_dir, ignore_errors=True)


'''
mutation validatePluginContribution {
    validatePluginContribution(
        pluginId: <plugin_id>
        repositoryUrl: "<repository_url>"
        branch: "<branch>"
        platform: "claude"
    ) {
        statusCode
        statusMessage
        result
        platform
        platformCompatible
        components {
            component
            items
        }
        failures {
            section
            status
            message
        }
        warnings {
            section
            status
            message
        }
        validationReport
    }
}
'''
