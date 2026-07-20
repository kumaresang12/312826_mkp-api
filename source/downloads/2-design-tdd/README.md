# 2-design-tdd Plugin for Claude Code

TDD generation orchestration pipeline for Oracle Cloud ERP projects. Automates the creation and review of Technical Design Documents using an AI-powered pipeline with 8 coordinated agents.

## Installation

### Windows
Double-click `install_plugin.bat` inside the `2-design-tdd/` folder.

### Mac / Linux
```bash
cd 2-design-tdd/
python install_plugin.py
```

The installer copies plugin files to `~/.claude/plugins/2-design-tdd/` and creates slash commands in `~/.claude/commands/`.

## Uninstallation

### Windows
Double-click `uninstall_plugin.bat` inside the `2-design-tdd/` folder.

### Mac / Linux
```bash
cd 2-design-tdd/
python uninstall_plugin.py
```

## Quick Start

1. **Set up a workspace** in any empty project directory:
   ```
   /2-design-tdd-setup
   ```
   This creates the directory structure, copies agents and scripts, imports TDD templates (.docx), and walks you through project configuration (PROJECT_CONTEXT.md).

2. **Place your FSD/FDD document** in `TDD Input/Requirement/`.

3. **Run the pipeline:**
   ```
   /2-design-tdd-generate
   ```
   Or invoke the orchestrator directly: *"Create TDD for INT4003 Receipt Advice integration"*

4. **Approve the plan** when prompted (mandatory gate after Phase 3).

5. **Receive your TDD** as a Word document (.docx) in `TDD Output/`.

## Commands

| Command | Description |
|---|---|
| `/2-design-tdd-setup` | Initialize a new TDD workspace (dirs, agents, scripts, templates, PROJECT_CONTEXT.md) |
| `/2-design-tdd-generate` | Validate workspace and launch the full 7-phase TDD pipeline |
| `/2-design-tdd-convert-to-word` | Convert a Markdown TDD to formatted Word (.docx) |
| `/2-design-tdd-setup-ralph` | Initialize a Ralph review-fix workspace for autonomous rework |
| `/2-design-tdd-check-prereqs` | Check all environment prerequisites |

## TDD Templates

Templates are `.docx` files that define the section structure for each object type:

| Object Type | Template | Typical Codes |
|---|---|---|
| Integration | `template/TDD_Template_Blank.docx` | `INT*` |
| Report | `template/TDD_Reports_Template.docx` | `RPT*`, `REP*` |
| Extension | `template/TDD_Extensions_Template.docx` | `EXT*` |

A default Integration template is included. Import custom templates for Reports and Extensions during setup.

## Workspace Structure (after setup)

```
your-project/
├── .claude/
│   ├── agents/                 # 8 agent definitions
│   ├── agent-memory/           # Persistent agent memory (per-project)
│   └── settings.local.json    # Tool permissions
├── TDD Input/
│   ├── Requirement/            # Place FSD/FDD documents here
│   └── Other Inputs/           # Supplementary reference material
├── TDD Output/                 # Generated artifacts (research, plan, TDD, findings)
├── TDD Review Comments/        # Final review documents
├── scripts/
│   ├── md_to_docx.py          # Markdown → Word converter
│   └── setup_ralph_review.py  # Ralph workspace initializer
├── template/
│   └── TDD_Template_Blank.docx # TDD section template
├── CLAUDE.md                   # Project guidance (generated during setup)
└── PROJECT_CONTEXT.md          # Project context (created during setup)
```

## Prerequisites

| Dependency | Required | Purpose |
|---|---|---|
| Python 3.8+ | Yes | Script runtime |
| python-docx | Yes | Markdown → Word conversion |
| Node.js 18+ | Yes | Claude Code CLI runtime |
| Claude Code CLI | Yes | Agent orchestration |
| ralph CLI | No | Autonomous review-fix loop (Phase 6) |

Run `/2-design-tdd-check-prereqs` to verify your environment.

## Review Decision Framework

| Decision | Criteria |
|---|---|
| **APPROVED** | Zero CRITICAL, zero MAJOR findings |
| **CONDITIONALLY APPROVED** | Zero CRITICAL, 1-2 MINOR remaining |
| **REWORK REQUIRED** | Any CRITICAL remaining, OR 3+ MAJOR remaining |

## Troubleshooting

**"PROJECT_CONTEXT.md not found"** — Run `/2-design-tdd-setup` to configure your workspace.

**"No TDD templates found"** — Run `/2-design-tdd-setup` to import templates, or manually place `.docx` template files in `template/`.

**python-docx import error** — Run `pip install python-docx`.

**ralph not found** — ralph is optional. Install it only if you need Phase 6 autonomous rework.

**Agent not found** — Run `/2-design-tdd-setup` to copy agent definitions to `.claude/agents/`.

## Plugin Structure

```
2-design-tdd/
├── .claude-plugin/
│   └── plugin.json             # Plugin manifest
├── agents/                     # 8 agent definitions (copied to workspace during setup)
├── skills/                     # 5 user-invocable skills
│   ├── setup/
│   ├── generate/
│   ├── convert-to-word/
│   ├── setup-ralph/
│   └── check-prereqs/
├── hooks/
│   └── hooks.json
├── scripts/                    # Bundled Python utilities (copied during setup)
├── templates/                  # Default TDD templates (copied during setup)
├── settings.json               # Default tool permissions
├── install_plugin.py           # Installer
├── install_plugin.bat          # Windows installer
├── uninstall_plugin.py         # Uninstaller
├── uninstall_plugin.bat        # Windows uninstaller
└── README.md
```
