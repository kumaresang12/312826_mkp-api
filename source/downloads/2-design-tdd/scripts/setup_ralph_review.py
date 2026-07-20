r"""
Initialize a ralph review-fix workspace for TDD review-fix cycle.

Usage:
    python scripts/setup_ralph_review.py \
      --object-code INT4003 \
      --workspace "/path/to/project" \
      --findings "TDD Output/INT4003_findings.md" \
      --document "TDD Output/INT4003_document.md" \
      --research-pack "TDD Output/INT4003_research_pack.md" \
      --plan "TDD Output/INT4003_plan.md" \
      --fsd "TDD Input/Requirement/FSD_INT4003.md"

Creates TDD Output/<ObjectCode>_ralph_review/ with:
  - PROMPT.md (goal + artifact paths + embedded findings + review criteria)
  - .ralph/ (initialized via ralph init --force)
  - .ralph/guardrails.md (project-specific rules)
  - .ralphignore (binary/template exclusions)
"""

import argparse
import subprocess
import sys
from pathlib import Path


def read_file(path: Path) -> str:
    """Read file contents, return empty string if not found."""
    if path.exists():
        return path.read_text(encoding="utf-8")
    print(f"WARNING: File not found: {path}")
    return ""


def build_prompt(
    object_code: str,
    workspace: Path,
    document_path: Path,
    research_pack_path: Path,
    plan_path: Path,
    fsd_path: Path,
    findings_content: str,
) -> str:
    """Build the PROMPT.md content for the ralph review-fix agent."""
    return f"""# TDD Review-Fix Agent — {object_code}

## Goal

Resolve ALL **CRITICAL** and **MAJOR** findings in the TDD document until the document reaches approval quality: **zero CRITICAL + zero MAJOR findings remaining**.

---

## Artifact Paths (absolute)

| Artifact | Path |
|---|---|
| TDD Document (edit this) | `{document_path}` |
| Research Pack (read-only reference) | `{research_pack_path}` |
| Plan (read-only reference) | `{plan_path}` |
| FSD (read-only reference) | `{fsd_path}` |

---

## Initial Findings

The following findings were produced by the Phase 5 review pipeline. Your job is to fix all CRITICAL and MAJOR items.

{findings_content}

---

## Review Dimensions

When verifying your fixes, check against ALL four review dimensions:

### 1. FSD Alignment
- Every FSD business rule must appear in the TDD
- Every FSD data mapping must be reflected accurately
- Every FSD test scenario must have a corresponding TDD test case
- Coverage score should be 95%+ for all requirement categories

### 2. Technical Accuracy
- REST API endpoints must match Oracle documentation (verified in research_pack)
- FBDI template columns must match the correct order and naming
- ESS job names and parameters must be accurate
- PL/SQL package/procedure names must be correct
- Adapter configurations must reference valid connection details

### 3. Cross-Section Consistency
- Field names must be identical everywhere they appear (use the Field Glossary in research_pack as the single source of truth)
- Test IDs (UT-{object_code}-NNN) must match between test scenario tables and any cross-references
- File paths and naming conventions must be consistent
- Cross-references between sections must resolve correctly

### 4. Structure & Template Compliance
- All mandatory TDD sections must be present
- Tables must have all required columns filled
- Formatting follows project conventions
- Naming conventions match PROJECT_CONTEXT.md standards

---

## Per-Rotation Process

Each rotation you must follow this sequence:

1. **READ** — Read the TDD document and the current findings (from handoff or initial findings above)
2. **REVIEW** — Identify which CRITICAL and MAJOR findings still exist in the document
3. **CLASSIFY** — For each remaining finding, determine the fix:
   - Is it a text correction? (field name, endpoint, column order)
   - Is it missing content? (missing section, missing test case, missing mapping)
   - Is it a structural issue? (wrong table format, missing cross-reference)
4. **FIX** — Apply surgical fixes to the TDD document:
   - Edit ONLY the specific lines/sections that address findings
   - Do NOT rewrite sections that have no findings against them
   - Use the Field Glossary from research_pack for every field name
   - Preserve all existing correct content
5. **VERIFY** — Re-read the changed sections to confirm fixes are correct and haven't introduced new issues
6. **HANDOFF** — Write a handoff summary listing:
   - Which findings were fixed (by ID)
   - Which findings remain (if any) and why
   - Any new issues discovered during fixing
7. **SIGNAL** — Choose your signal:
   - `DONE` — All CRITICAL and MAJOR findings are resolved
   - `CONTINUE` — Progress was made but more findings remain
   - `STUCK` — Cannot resolve remaining findings (after 3 fix attempts)

---

## Success Criteria

- [ ] Zero CRITICAL findings remaining
- [ ] Zero MAJOR findings remaining
- [ ] Field names consistent with Field Glossary throughout
- [ ] All cross-references resolve correctly
- [ ] No new issues introduced by fixes

---

## Constraints

1. **Surgical fixes only** — do NOT rewrite entire sections; change only what is needed to address specific findings
2. **Field Glossary is truth** — every field name in the TDD must match the Field Glossary in research_pack exactly
3. **Max 3 fix attempts** — if findings persist after 3 fix rotations, signal STUCK with a summary of what remains
4. **Preserve structure** — do not move, rename, or reorder sections unless a finding specifically requires it
5. **One document** — all fixes go into the single TDD document at the path above
"""


def build_guardrails(object_code: str) -> str:
    """Build .ralph/guardrails.md with project-specific rules."""
    return f"""# Guardrails — TDD Review-Fix for {object_code}

## Field Naming Rules
- ALWAYS use the Field Glossary from the research_pack as the single source of truth
- FSD display names, REST API attribute names, and FBDI column names may differ — the glossary maps between them
- When a finding says "wrong field name", look up the correct name in the glossary before editing

## Fix Patterns
- For missing test cases: add them to the Unit Test section using the pattern UT-{object_code}-NNN
- For incorrect API endpoints: verify against the research_pack REST API section
- For FBDI column issues: verify column order and names against research_pack FBDI section
- For missing business rules: check the FSD and add the rule to the appropriate TDD section

## Naming Conventions
- Object Code: {object_code}
- Test ID format: UT-{object_code}-NNN (three-digit zero-padded)
- File naming: per PROJECT_CONTEXT.md Section 7
- Integration naming follows PROJECT_CONTEXT.md Section 8 conventions

## Do NOT
- Change the document structure or section ordering without a specific finding requiring it
- Add content not traceable to the FSD, research_pack, or plan
- Remove existing correct content while fixing other issues
- Modify the research_pack, plan, or FSD files (read-only references)
"""


def build_ralphignore() -> str:
    """Build .ralphignore to exclude binary and template files."""
    return """# Binary files
*.docx
*.doc
*.xlsx
*.xls
*.pdf
*.png
*.jpg
*.jpeg
*.gif

# Template directory (read-only reference)
template/

# Python cache
__pycache__/
*.pyc

# Agent definitions (not part of review scope)
.claude/

# Other inputs (read-only)
TDD Input/
"""


def main():
    parser = argparse.ArgumentParser(
        description="Initialize a ralph review-fix workspace for TDD review-fix cycle."
    )
    parser.add_argument(
        "--object-code", required=True, help="Integration object code (e.g., INT4003)"
    )
    parser.add_argument(
        "--workspace", required=True, help="Workspace root directory"
    )
    parser.add_argument(
        "--findings", required=True, help="Path to findings markdown file"
    )
    parser.add_argument(
        "--document", required=True, help="Path to TDD document markdown file"
    )
    parser.add_argument(
        "--research-pack", required=True, help="Path to research pack markdown file"
    )
    parser.add_argument(
        "--plan", required=True, help="Path to plan markdown file"
    )
    parser.add_argument(
        "--fsd", required=True, help="Path to FSD document"
    )

    args = parser.parse_args()

    workspace = Path(args.workspace).resolve()
    object_code = args.object_code

    # Resolve all paths relative to workspace if not absolute
    def resolve_path(p: str) -> Path:
        path = Path(p)
        if not path.is_absolute():
            path = workspace / path
        return path.resolve()

    findings_path = resolve_path(args.findings)
    document_path = resolve_path(args.document)
    research_pack_path = resolve_path(args.research_pack)
    plan_path = resolve_path(args.plan)
    fsd_path = resolve_path(args.fsd)

    # Validate critical files exist
    for label, path in [
        ("Findings", findings_path),
        ("Document", document_path),
        ("Research Pack", research_pack_path),
        ("Plan", plan_path),
    ]:
        if not path.exists():
            print(f"ERROR: {label} not found: {path}")
            sys.exit(1)

    if not fsd_path.exists():
        print(f"WARNING: FSD not found: {fsd_path} (continuing without FSD)")

    # Create ralph review directory
    ralph_dir = workspace / "TDD Output" / f"{object_code}_ralph_review"
    ralph_dir.mkdir(parents=True, exist_ok=True)
    print(f"Created ralph review directory: {ralph_dir}")

    # Run ralph init --force
    try:
        result = subprocess.run(
            ["ralph", "init", "--force"],
            cwd=str(ralph_dir),
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            print(f"ERROR: ralph init failed (exit code {result.returncode})")
            print(f"stderr: {result.stderr}")
            sys.exit(1)
        print(f"Initialized ralph workspace: {result.stdout.strip()}")
    except FileNotFoundError:
        print("ERROR: 'ralph' command not found. Ensure ralph is installed and on PATH.")
        sys.exit(1)

    # Read findings content
    findings_content = read_file(findings_path)

    # Write PROMPT.md
    prompt_content = build_prompt(
        object_code=object_code,
        workspace=workspace,
        document_path=document_path,
        research_pack_path=research_pack_path,
        plan_path=plan_path,
        fsd_path=fsd_path,
        findings_content=findings_content,
    )
    prompt_file = ralph_dir / "PROMPT.md"
    prompt_file.write_text(prompt_content, encoding="utf-8")
    print(f"Wrote PROMPT.md: {prompt_file}")

    # Write .ralph/guardrails.md
    ralph_internal = ralph_dir / ".ralph"
    ralph_internal.mkdir(parents=True, exist_ok=True)
    guardrails_file = ralph_internal / "guardrails.md"
    guardrails_file.write_text(build_guardrails(object_code), encoding="utf-8")
    print(f"Wrote guardrails.md: {guardrails_file}")

    # Write .ralphignore
    ralphignore_file = ralph_dir / ".ralphignore"
    ralphignore_file.write_text(build_ralphignore(), encoding="utf-8")
    print(f"Wrote .ralphignore: {ralphignore_file}")

    print(f"\nRalph review workspace ready: {ralph_dir}")
    print(f"Next step: cd \"{ralph_dir}\" && ralph run --max 5 --agents claude")


if __name__ == "__main__":
    main()
