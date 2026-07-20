"""
Convert TDD markdown to formatted Word document (.docx).

Usage:
    python md_to_docx.py <input.md> <output.docx>

Parses TDD-specific markdown (headings, tables, code blocks, lists, blockquotes)
and produces a styled Word document using python-docx.
"""

import sys
import re
from pathlib import Path
from docx import Document
from docx.shared import Pt, Inches, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn, nsdecls
from docx.oxml import parse_xml


def setup_styles(doc):
    """Configure document styles for TDD formatting."""
    style = doc.styles['Normal']
    font = style.font
    font.name = 'Calibri'
    font.size = Pt(10)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.space_before = Pt(2)

    for i in range(1, 5):
        h = doc.styles[f'Heading {i}']
        h.font.name = 'Calibri'
        h.font.color.rgb = RGBColor(0x1F, 0x38, 0x64)
        if i == 1:
            h.font.size = Pt(18)
            h.paragraph_format.space_before = Pt(24)
        elif i == 2:
            h.font.size = Pt(15)
            h.paragraph_format.space_before = Pt(18)
        elif i == 3:
            h.font.size = Pt(12)
            h.paragraph_format.space_before = Pt(12)
        elif i == 4:
            h.font.size = Pt(11)
            h.paragraph_format.space_before = Pt(8)

    # Code block style
    if 'Code Block' not in [s.name for s in doc.styles]:
        code_style = doc.styles.add_style('Code Block', WD_STYLE_TYPE.PARAGRAPH)
        code_style.font.name = 'Consolas'
        code_style.font.size = Pt(8.5)
        code_style.paragraph_format.space_before = Pt(2)
        code_style.paragraph_format.space_after = Pt(2)
        code_style.paragraph_format.left_indent = Cm(0.5)

    # Blockquote style
    if 'Block Quote' not in [s.name for s in doc.styles]:
        bq_style = doc.styles.add_style('Block Quote', WD_STYLE_TYPE.PARAGRAPH)
        bq_style.font.name = 'Calibri'
        bq_style.font.size = Pt(10)
        bq_style.font.italic = True
        bq_style.font.color.rgb = RGBColor(0x44, 0x44, 0x44)
        bq_style.paragraph_format.left_indent = Cm(1.0)
        bq_style.paragraph_format.space_before = Pt(4)
        bq_style.paragraph_format.space_after = Pt(4)


def set_table_style(table):
    """Apply formatting to a table."""
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    # Set header row shading
    if table.rows:
        for cell in table.rows[0].cells:
            shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="1F3864" w:val="clear"/>')
            cell._tc.get_or_add_tcPr().append(shading)
            for p in cell.paragraphs:
                for run in p.runs:
                    run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
                    run.font.bold = True
                    run.font.size = Pt(9)

    # Set alternating row shading and font
    for i, row in enumerate(table.rows):
        for cell in row.cells:
            for p in cell.paragraphs:
                p.paragraph_format.space_before = Pt(1)
                p.paragraph_format.space_after = Pt(1)
                for run in p.runs:
                    run.font.name = 'Calibri'
                    if i == 0:
                        run.font.size = Pt(9)
                    else:
                        run.font.size = Pt(9)
            if i > 0 and i % 2 == 0:
                for cell in row.cells:
                    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F2F2F2" w:val="clear"/>')
                    cell._tc.get_or_add_tcPr().append(shading)

    # Set borders
    tbl = table._tbl
    tbl_pr = tbl.tblPr if tbl.tblPr is not None else parse_xml(f'<w:tblPr {nsdecls("w")}/>')
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '  <w:top w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '  <w:left w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '  <w:bottom w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '  <w:right w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '  <w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '</w:tblBorders>'
    )
    tbl_pr.append(borders)


def add_formatted_text(paragraph, text):
    """Parse inline markdown formatting (bold, italic, code) and add runs."""
    # Pattern for inline code, bold, italic
    parts = re.split(r'(`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)', text)
    for part in parts:
        if not part:
            continue
        if part.startswith('`') and part.endswith('`'):
            run = paragraph.add_run(part[1:-1])
            run.font.name = 'Consolas'
            run.font.size = Pt(9)
            run.font.color.rgb = RGBColor(0x80, 0x00, 0x00)
        elif part.startswith('**') and part.endswith('**'):
            run = paragraph.add_run(part[2:-2])
            run.bold = True
        elif part.startswith('*') and part.endswith('*') and not part.startswith('**'):
            run = paragraph.add_run(part[1:-1])
            run.italic = True
        else:
            paragraph.add_run(part)


def parse_table(lines):
    """Parse markdown table lines into rows of cells."""
    rows = []
    for line in lines:
        line = line.strip()
        if line.startswith('|') and line.endswith('|'):
            cells = [c.strip() for c in line[1:-1].split('|')]
            # Skip separator row
            if all(re.match(r'^[-:]+$', c) for c in cells):
                continue
            rows.append(cells)
    return rows


def convert_md_to_docx(md_path, docx_path):
    """Main conversion function."""
    with open(md_path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = content.split('\n')
    doc = Document()

    # Page setup
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.left_margin = Cm(2.0)
    section.right_margin = Cm(2.0)
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(2.0)

    setup_styles(doc)

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Skip empty lines
        if not stripped:
            i += 1
            continue

        # Horizontal rule
        if stripped == '---':
            # Add a thin horizontal line
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(6)
            p.paragraph_format.space_after = Pt(6)
            # Add border-bottom to paragraph
            pPr = p._p.get_or_add_pPr()
            pBdr = parse_xml(
                f'<w:pBdr {nsdecls("w")}>'
                '  <w:bottom w:val="single" w:sz="6" w:space="1" w:color="BFBFBF"/>'
                '</w:pBdr>'
            )
            pPr.append(pBdr)
            i += 1
            continue

        # Headings
        heading_match = re.match(r'^(#{1,4})\s+(.*)', stripped)
        if heading_match:
            level = len(heading_match.group(1))
            text = heading_match.group(2)
            p = doc.add_heading(level=level)
            add_formatted_text(p, text)
            i += 1
            continue

        # Code block
        if stripped.startswith('```'):
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].strip().startswith('```'):
                code_lines.append(lines[i])
                i += 1
            i += 1  # skip closing ```

            for cl in code_lines:
                p = doc.add_paragraph(style='Code Block')
                p.add_run(cl)
            continue

        # Table
        if stripped.startswith('|'):
            table_lines = []
            while i < len(lines) and lines[i].strip().startswith('|'):
                table_lines.append(lines[i])
                i += 1

            rows = parse_table(table_lines)
            if not rows:
                continue

            num_cols = len(rows[0])
            table = doc.add_table(rows=len(rows), cols=num_cols)
            table.autofit = True

            for r_idx, row in enumerate(rows):
                for c_idx, cell_text in enumerate(row):
                    if c_idx < num_cols:
                        cell = table.cell(r_idx, c_idx)
                        cell.text = ''
                        p = cell.paragraphs[0]
                        add_formatted_text(p, cell_text)

            set_table_style(table)
            doc.add_paragraph()  # spacing after table
            continue

        # Blockquote
        if stripped.startswith('>'):
            bq_text = stripped[1:].strip()
            # Collect multi-line blockquotes
            while i + 1 < len(lines) and lines[i + 1].strip().startswith('>'):
                i += 1
                bq_text += ' ' + lines[i].strip()[1:].strip()
            p = doc.add_paragraph(style='Block Quote')
            add_formatted_text(p, bq_text)
            i += 1
            continue

        # Unordered list
        list_match = re.match(r'^(\s*)[-*]\s+(.*)', line)
        if list_match:
            text = list_match.group(2)
            p = doc.add_paragraph(style='List Bullet')
            add_formatted_text(p, text)
            i += 1
            continue

        # Ordered list
        ol_match = re.match(r'^(\s*)\d+\.\s+(.*)', stripped)
        if ol_match:
            text = ol_match.group(2)
            p = doc.add_paragraph(style='List Number')
            add_formatted_text(p, text)
            i += 1
            continue

        # Normal paragraph
        p = doc.add_paragraph()
        add_formatted_text(p, stripped)
        i += 1

    doc.save(docx_path)
    print(f"Saved: {docx_path}")


if __name__ == '__main__':
    if len(sys.argv) != 3:
        print(f"Usage: {sys.argv[0]} <input.md> <output.docx>")
        sys.exit(1)
    convert_md_to_docx(sys.argv[1], sys.argv[2])
