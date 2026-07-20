---
name: check-prereqs
description: Check all prerequisites for the TDD-Gen pipeline (Python, python-docx, Node.js, Claude Code CLI, ralph CLI)
user_invocable: true
---

# Check TDD-Gen Prerequisites

Run the following prerequisite checks and report results in a status table. For each item, check availability and version.

## Checks to Perform

### 1. Python 3.8+
```bash
python --version
```
Pass if version >= 3.8. If not found, try `python3 --version`.

### 2. pip
```bash
python -m pip --version
```

### 3. python-docx
```bash
python -m pip show python-docx
```
Report the installed version. If missing, suggest: `pip install python-docx`

### 4. Node.js 18+
```bash
node --version
```
Pass if major version >= 18.

### 5. Claude Code CLI
```bash
claude --version
```

### 6. ralph CLI
```bash
ralph --version
```
This is optional — only needed for Phase 6 (autonomous rework).

## Output Format

Present results as a table:

| Prerequisite | Status | Version / Details |
|---|---|---|
| Python 3.8+ | OK / MISSING | version |
| pip | OK / MISSING | version |
| python-docx | OK / MISSING | version |
| Node.js 18+ | OK / MISSING | version |
| Claude Code CLI | OK / MISSING | version |
| ralph CLI | OK / MISSING (optional) | version |

After the table, summarize:
- If all required prerequisites are met, report "All prerequisites satisfied."
- If any required prerequisite is missing, list remediation steps.
- Always note that ralph is optional (only needed for Phase 6 rework).
