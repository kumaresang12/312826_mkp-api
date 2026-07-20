---
name: generate
description: Run the TDD generation pipeline — validates workspace, checks for FSD documents, and launches the orchestrator agent
user_invocable: true
---

# Run TDD Generation Pipeline

You are launching the TDD generation pipeline. Follow these steps:

## Step 1: Validate Workspace

Check that the workspace is properly set up:

1. **PROJECT_CONTEXT.md** must exist in the workspace root. If missing, tell the user:
   > "PROJECT_CONTEXT.md not found. Run `/2-design-tdd-setup` first to configure your workspace."
   Stop here.

2. **At least one TDD template** must exist in `template/` (a `.docx` file such as `TDD_Template_Blank.docx`). If none found:
   > "No TDD templates found in template/. Run `/2-design-tdd-setup` to import templates."
   Stop here.

3. **Agent definitions** must exist in `.claude/agents/`. Check for `tdd-generation-orchestrator.md`. If missing:
   > "Agent definitions not found. Run `/2-design-tdd-setup` to initialize the workspace."
   Stop here.

4. **Scripts** must exist: `scripts/md_to_docx.py` and `scripts/setup_ralph_review.py`. If missing:
   > "Pipeline scripts not found. Run `/2-design-tdd-setup` to copy scripts."
   Stop here.

## Step 2: Check for FSD/FDD Documents

Scan `TDD Input/Requirement/` for documents (.doc, .docx, .md, .pdf, .txt).

- If **one document** found: report it and proceed.
- If **multiple documents** found: list them and ask the user which one to use.
- If **no documents** found: ask the user to either:
  - Place an FSD/FDD document in `TDD Input/Requirement/` and retry
  - Describe the requirement verbally (the orchestrator can capture it)

Also scan `TDD Input/Other Inputs/` and note any supplementary documents.

## Step 3: Get User Intent

If the user didn't provide a specific request with the skill invocation, ask:
> "What TDD would you like to generate? For example: 'Create TDD for INT4003 Receipt Advice integration'"

## Step 4: Launch Orchestrator

Invoke the `tdd-generation-orchestrator` agent using the Task tool:

```
Task(
  subagent_type="tdd-generation-orchestrator",
  prompt="<user's request>
    Requirement location: TDD Input/Requirement/<filename>
    Supplementary docs: <paths if any>
    Workspace: <current working directory>"
)
```

The orchestrator handles all 7 phases (INTAKE → RESEARCH → PLAN → GENERATE → REVIEW → REWORK → DELIVER) and will interact with the user for plan approval.

**Important:** Do NOT fork context. The orchestrator needs to interact with the user for the mandatory plan approval gate in Phase 3.
