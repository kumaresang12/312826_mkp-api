---
name: setup-ralph
description: Initialize a Ralph review-fix workspace for autonomous rework of a TDD document
user_invocable: true
---

# Initialize Ralph Review Workspace

You are setting up a Ralph review-fix workspace for autonomous rework of a TDD document.

## Step 1: Get Object Code

If the user provided an object code with the skill invocation, use that.

Otherwise, scan `TDD Output/` for existing artifacts to identify available object codes:

```bash
ls TDD Output/*_document.md 2>/dev/null
```

Extract object codes from filenames (the part before `_document.md`). If multiple found, ask the user which one. If none found, ask the user for the object code.

## Step 2: Verify Required Artifacts

Check that all required artifacts exist in `TDD Output/`:

| Artifact | Path | Required |
|---|---|---|
| TDD Document | `TDD Output/<ObjectCode>_document.md` | Yes |
| Findings | `TDD Output/<ObjectCode>_findings.md` | Yes |
| Research Pack | `TDD Output/<ObjectCode>_research_pack.md` | Yes |
| Plan | `TDD Output/<ObjectCode>_plan.md` | Yes |

Also locate the FSD document in `TDD Input/Requirement/`. If multiple documents exist, ask the user which one corresponds to this object code.

If any required artifact is missing, report which ones and stop.

## Step 3: Verify ralph CLI

```bash
ralph --version
```

If ralph is not found:
> "ralph CLI is not installed. Install it before running the review-fix loop. See your project's prerequisites documentation."

## Step 4: Verify Setup Script

Check that `scripts/setup_ralph_review.py` exists. If missing:
> "Setup script not found. Run `/2-design-tdd-setup` to install pipeline scripts."

## Step 5: Run Setup

Get the absolute path to the workspace root, then run:

```bash
python scripts/setup_ralph_review.py \
  --object-code <ObjectCode> \
  --workspace "<absolute_workspace_path>" \
  --findings "TDD Output/<ObjectCode>_findings.md" \
  --document "TDD Output/<ObjectCode>_document.md" \
  --research-pack "TDD Output/<ObjectCode>_research_pack.md" \
  --plan "TDD Output/<ObjectCode>_plan.md" \
  --fsd "TDD Input/Requirement/<fsd_file>"
```

## Step 6: Report & Next Steps

On success, report:
> Ralph workspace created at: `TDD Output/<ObjectCode>_ralph_review/`

Then provide the command to run the review-fix loop:
```bash
cd "TDD Output/<ObjectCode>_ralph_review" && ralph run --max 5 --agents claude
```

Explain exit codes:
- `0` — All CRITICAL + MAJOR findings resolved (approved)
- `2` — Agent stuck after 3 fix attempts
- `3` — Max rotations reached
- `4` — Budget/resource exhausted
