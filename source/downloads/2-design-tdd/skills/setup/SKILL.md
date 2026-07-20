---
name: setup
description: Set up a new TDD-Gen workspace — checks prerequisites, creates directories, configures PROJECT_CONTEXT.md, imports TDD templates, and copies pipeline scripts
user_invocable: true
---

# TDD-Gen Workspace Setup

You are setting up a new TDD-Gen workspace in the current working directory. Follow these phases in order. Be conversational — explain what you're doing at each step and ask the user for input where needed.

---

## Phase 1: Prerequisite Check

Run these checks and report a quick summary (don't stop on optional failures):

```bash
python --version
```
```bash
python -m pip show python-docx
```
```bash
claude --version
```
```bash
ralph --version
```

Report results. If `python-docx` is missing, offer to install it:
```bash
pip install python-docx
```

If `ralph` is missing, note it's optional (only for Phase 6 rework) and continue.

---

## Phase 2: Create Workspace Directories

Create the standard workspace directory structure:

```bash
mkdir -p "TDD Input/Requirement"
mkdir -p "TDD Input/Other Inputs"
mkdir -p "TDD Output"
mkdir -p "TDD Review Comments"
mkdir -p "scripts"
mkdir -p "template"
mkdir -p ".claude/agents"
mkdir -p ".claude/agent-memory/tdd-generation-orchestrator"
mkdir -p ".claude/agent-memory/research-specialist"
mkdir -p ".claude/agent-memory/tdd-planner"
mkdir -p ".claude/agent-memory/tdd-generator"
mkdir -p ".claude/agent-memory/fsd-alignment-reviewer"
mkdir -p ".claude/agent-memory/technical-accuracy-reviewer"
mkdir -p ".claude/agent-memory/consistency-reviewer"
mkdir -p ".claude/agent-memory/structure-reviewer"
```

---

## Phase 3: Copy Pipeline Scripts

Copy the bundled scripts from the plugin to the user's workspace. The plugin root is available as `${CLAUDE_PLUGIN_ROOT}` in shell commands, but since that may not interpolate in all contexts, locate the plugin's `scripts/` directory relative to this skill file.

Use the Read tool to read each script from the plugin's `scripts/` directory, then use the Write tool to write them to the workspace:

**Scripts to copy:**
1. `md_to_docx.py` — read from the plugin's `scripts/md_to_docx.py` (sibling of the `skills/` directory) and write to `scripts/md_to_docx.py` in the workspace
2. `setup_ralph_review.py` — read from the plugin's `scripts/setup_ralph_review.py` and write to `scripts/setup_ralph_review.py` in the workspace

The plugin files are located relative to this SKILL.md file: go up two levels from `skills/setup/` to reach the plugin root, then into `scripts/`.

---

## Phase 4: Copy Agent Definitions

Copy all 8 agent definition files from the plugin's `agents/` directory to the workspace's `.claude/agents/` directory.

**Agent files to copy** (from plugin `agents/` → workspace `.claude/agents/`):
1. `tdd-generation-orchestrator.md`
2. `research-specialist.md`
3. `tdd-planner.md`
4. `tdd-generator.md`
5. `fsd-alignment-reviewer.md`
6. `technical-accuracy-reviewer.md`
7. `consistency-reviewer.md`
8. `structure-reviewer.md`

Read each from the plugin's `agents/` directory and write to `.claude/agents/` in the workspace.

---

## Phase 5: Copy Default TDD Templates

Copy the default TDD template from the plugin's `templates/` directory to the workspace's `template/` directory:

```python
python -c "import shutil; shutil.copy2('<plugin_templates_path>/TDD_Template_Blank.docx', 'template/TDD_Template_Blank.docx')"
```

After copying, tell the user:
> "Default TDD template (Integration) has been installed. This `.docx` file defines the section structure for Integration TDDs."

Then ask: **"Do you have custom TDD templates (.docx) to import for any object type (Integration, Reports, Extensions)?"**

If yes, for each type the user wants to import:
1. Ask for the file path to the `.docx` template
2. Copy it to `template/` with an appropriate name:
   - Integration: `TDD_Template_Blank.docx` (overwrites default)
   - Reports: `TDD_Reports_Template.docx`
   - Extensions: `TDD_Extensions_Template.docx`
3. Confirm the import

If no, continue with the default template.

---

## Phase 6: Configure PROJECT_CONTEXT.md

Check if `PROJECT_CONTEXT.md` already exists in the workspace.

**If it exists:** Ask the user if they want to keep it, back it up and replace, or overwrite.

**If it doesn't exist (or user chose to replace):** Ask the user:

> "How would you like to configure your project context?"
> 1. **Import** — I have a PROJECT_CONTEXT.md file ready (provide the path)
> 2. **Interactive wizard** — Answer questions and I'll generate it
> 3. **Skip for now** — I'll create it later

### Option 1: Import
Ask for the file path, read it, write to `PROJECT_CONTEXT.md`. Validate that all 11 expected section markers exist (`## 1.` through `## 11.`). Report any missing sections.

### Option 2: Interactive Wizard
Read the bundled template from the plugin's `skills/setup/PROJECT_CONTEXT_TEMPLATE.md`.

Walk the user through these questions conversationally (show defaults in brackets, accept Enter for default):

**Client Information:**
- Client full name [Acme Corporation]
- Client short code, 3-4 chars [ACME]
- Stock ticker [N/A]
- Headquarters location
- Number of employees (approx)
- Parent company [N/A]
- Annual revenue [N/A]

**Industry:**
- Industry [Manufacturing]
- Industry sub-sectors
- Brief company description (1-2 sentences)

**ERP Transformation:**
- Legacy ERP system [SAP ECC]
- Target ERP platform [Oracle Cloud ERP SaaS]
- Project name [ERP Transformation]
- Project type [ERP Transformation]
- Delivery partner / SI
- Implementation duration [18 months]

**Scope:**
- Oracle modules in scope (comma-separated) [ERP (Finance), SCM]
- Integration middleware [Oracle Integration Cloud (OIC)]
- Environments (comma-separated) [DEV, SIT, UAT, PROD]

**Integration Counts:**
- Total integrations [TBD]
- Total reports [TBD]
- Total conversions [TBD]

**Document Naming:**
- Document TCM code for TDD [P906]
- Document abbreviation for TDD [TDD]
- Document name prefix [<SHORT_CODE> P906 TDD]
- Object code format [INT<StreamPrefix><Number>]
- Package prefix [com.<shortcode>]

**Team & Notes:**
- Key team members (or leave blank)
- Working notes / constraints (or leave blank)

After collecting all answers, substitute `{{PLACEHOLDER}}` tokens in the template and write the result to `PROJECT_CONTEXT.md`. Validate all 11 sections are present.

### Option 3: Skip
Tell the user they can run `/2-design-tdd-setup` again later, or create `PROJECT_CONTEXT.md` manually using the template.

---

## Phase 7: Generate Workspace CLAUDE.md

Generate a `CLAUDE.md` file in the workspace root. This file provides guidance to Claude Code when working in the project. Use the following structure — adapt the content based on the PROJECT_CONTEXT.md values if available:

The CLAUDE.md should contain:
- **Project Overview** — TDD generation orchestration workspace for Oracle Cloud ERP projects
- **Environment** — Platform, shell, agent permissions
- **Prerequisites** — Python 3.x, python-docx, ralph CLI
- **How to Run the Pipeline** — invoke orchestrator with a request, place FSD documents in TDD Input/Requirement/
- **Common Commands** — md_to_docx conversion, ralph setup, ralph loop
- **Architecture** — Sequential Specialists pipeline diagram (7 phases)
- **Agents** — table of all 8 agents with model, phase, role:
  - tdd-generation-orchestrator (Sonnet, Coordinator)
  - research-specialist (Opus, Phase 2)
  - tdd-planner (Opus, Phase 3)
  - tdd-generator (Opus, Phase 4)
  - fsd-alignment-reviewer (Sonnet, Phase 5)
  - technical-accuracy-reviewer (Opus, Phase 5)
  - consistency-reviewer (Sonnet, Phase 5)
  - structure-reviewer (Haiku, Phase 5)
- **Workspace Layout** — directory structure and artifact descriptions
- **TDD Templates** — `.docx` templates with object type mapping
- **Document Naming Convention** — referencing PROJECT_CONTEXT.md Section 7-8
- **Review Decision Framework** — APPROVED, CONDITIONALLY APPROVED, REWORK REQUIRED criteria

Read the orchestrator agent file from `.claude/agents/tdd-generation-orchestrator.md` to extract the architecture diagram and agent roster, then compose the CLAUDE.md.

---

## Phase 8: Copy Settings

Write `.claude/settings.local.json` with the standard permissions:

```json
{
  "permissions": {
    "allow": [
      "Bash(python:*)",
      "Bash(where:*)",
      "Bash(ls:*)",
      "Bash(pip install:*)",
      "Bash(ralph-loop:*)",
      "Bash(ralph:*)",
      "Bash(pip show:*)",
      "WebSearch",
      "Bash(PYTHONIOENCODING=utf-8 ralph run:*)",
      "Bash(PYTHONIOENCODING=utf-8 ralph reset:*)",
      "Bash(unset:*)"
    ]
  }
}
```

---

## Phase 9: Create Agent Memory Stubs

For each of the 8 agents, create an empty `MEMORY.md` file:

```
.claude/agent-memory/<agent-name>/MEMORY.md
```

Each file should contain just a comment: `<!-- Agent memory - populated during pipeline execution -->`

---

## Phase 10: Validation & Summary

Validate the workspace by checking all required files and directories exist:

**Required files:**
- `CLAUDE.md`
- `.claude/settings.local.json`
- `.claude/agents/tdd-generation-orchestrator.md` (and all 7 other agents)
- `scripts/md_to_docx.py`
- `scripts/setup_ralph_review.py`

**Required directories:**
- `TDD Input/Requirement/`
- `TDD Input/Other Inputs/`
- `TDD Output/`
- `TDD Review Comments/`

**TDD templates** (at least one `.docx` file should exist in `template/`).

**PROJECT_CONTEXT.md** — report whether configured or pending.

Present results as a summary table, then print next steps:

```
NEXT STEPS:
1. Place your FSD/FDD document in TDD Input/Requirement/
2. Run the pipeline: invoke the tdd-generation-orchestrator agent with
   "Create TDD for <your integration name>"
   Or use: /2-design-tdd-generate
```
