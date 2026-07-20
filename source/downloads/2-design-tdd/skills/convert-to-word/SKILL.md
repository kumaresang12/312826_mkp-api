---
name: convert-to-word
description: Convert a Markdown TDD document to formatted Word (.docx) using the pipeline's conversion script
user_invocable: true
---

# Convert Markdown TDD to Word Document

You are converting a Markdown TDD document to a formatted Word (.docx) file.

## Step 1: Determine Input File

If the user provided a specific file path with the skill invocation, use that.

Otherwise, scan `TDD Output/` for files matching `*_document.md`:

```bash
ls TDD Output/*_document.md 2>/dev/null
```

- If **one file** found: confirm with the user and proceed.
- If **multiple files** found: list them and ask the user which one to convert.
- If **no files** found: ask the user for the path to the Markdown file.

## Step 2: Determine Output Path

If the user provided an output path, use that.

Otherwise, derive the output filename:
- If `PROJECT_CONTEXT.md` exists, read Section 7-8 for the naming convention and construct the filename accordingly (typically `<Prefix> <ObjectCode> <Description> DRAFT v1a.docx`).
- If no naming convention available, use the same base name with `.docx` extension in `TDD Output/`.

## Step 3: Verify Script Exists

Check that `scripts/md_to_docx.py` exists. If missing:
> "Conversion script not found at scripts/md_to_docx.py. Run `/2-design-tdd-setup` to install it."

## Step 4: Run Conversion

```bash
python scripts/md_to_docx.py "<input_path>" "<output_path>"
```

Report the result:
- On success: "Word document created: `<output_path>`"
- On failure: Show the error output and suggest troubleshooting (check python-docx is installed, check input file format)
