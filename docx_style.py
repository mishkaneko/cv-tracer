import os
import re
from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_TAB_ALIGNMENT, WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.oxml import parse_xml, OxmlElement
from docx.oxml.ns import qn

# --- Theme Configuration ---
PRIMARY_COLOR = RGBColor(26, 54, 93)     # Deep Navy (#1A365D)
JOB_TITLE_COLOR = RGBColor(37, 99, 235)  # Royal Blue (#2563EB)
SECONDARY_COLOR = RGBColor(43, 108, 176) # Accent Blue (#2B6CB0)
TEXT_COLOR = RGBColor(51, 65, 85)        # Dark Slate (#334155)
DATE_COLOR = RGBColor(100, 116, 139)     # Soft Muted Gray (#64748B)
MUTED_COLOR = RGBColor(148, 163, 184)    # Light Slate (#94A3B8)

FONT_FAMILY = 'Calibri'
MARGIN_INCHES = 0.6
RIGHT_MARGIN_POSITION = 7.3  # Page width (8.5") - (0.6" * 2)
QR_CODE_PATH = os.path.join("data", "portfolio-qrcode.png")
QR_CODE_WIDTH = Inches(0.78)
QR_COLUMN_WIDTH = 1.15


# --- Helper Abstractions ---

def set_run_font(run, font_size=10, color=TEXT_COLOR, bold=False, italic=False):
    """Unified font styling helper to eliminate repetitive font property assignments."""
    run.font.name = FONT_FAMILY
    run.font.size = Pt(font_size)
    run.font.color.rgb = color
    run.bold = bold
    run.italic = italic
    return run


def apply_bottom_border(paragraph, color_hex="2B6CB0"):
    """Applies a styled bottom border under section headers."""
    pBdr = parse_xml(
        f'<w:pBdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        f'<w:bottom w:val="single" w:sz="12" w:space="4" w:color="{color_hex}"/>'
        f'</w:pBdr>'
    )
    paragraph._p.get_or_add_pPr().append(pBdr)


def add_hyperlink(paragraph, url, text, font_size=10, bold=False):
    """Inserts a native, clickable hyperlink into a python-docx paragraph."""
    full_url = url if url.startswith(('http://', 'https://', 'mailto:')) else f'https://{url}'
    r_id = paragraph.part.relate_to(
        full_url, 
        'http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink', 
        is_external=True
    )

    hyperlink = OxmlElement('w:hyperlink')
    hyperlink.set(qn('r:id'), r_id)

    new_run = OxmlElement('w:r')
    rPr = OxmlElement('w:rPr')

    for element_name, val in [('w:color', '2563EB'), ('w:u', 'single')]:
        el = OxmlElement(element_name)
        el.set(qn('w:val'), val)
        rPr.append(el)

    font = OxmlElement('w:rFonts')
    font.set(qn('w:ascii'), FONT_FAMILY)
    font.set(qn('w:hAnsi'), FONT_FAMILY)
    rPr.append(font)

    sz = OxmlElement('w:sz')
    sz.set(qn('w:val'), str(int(font_size * 2)))
    rPr.append(sz)

    if bold:
        rPr.append(OxmlElement('w:b'))

    new_run.append(rPr)
    text_node = OxmlElement('w:t')
    text_node.text = text
    new_run.append(text_node)

    hyperlink.append(new_run)
    paragraph._p.append(hyperlink)


def add_formatted_text(paragraph, text, default_color=TEXT_COLOR, font_size=10):
    """Parses markdown links, raw URLs, bold (**), and italics (*)."""
    token_pattern = r'(\[.*?\]\([^\s\)]+\)|https?://[^\s]+|www\.[^\s]+|\*\*.*?\*\*|\*.*?\*)'
    tokens = re.split(token_pattern, text)

    for token in tokens:
        if not token:
            continue

        # Markdown Link
        md_link_match = re.match(r'\[(.*?)\]\(([^\s\)]+)\)', token)
        if md_link_match:
            link_text, url = md_link_match.groups()
            add_hyperlink(paragraph, url, link_text, font_size=font_size)
            continue

        # Raw URL
        if re.match(r'(https?://[^\s]+|www\.[^\s]+)', token):
            add_hyperlink(paragraph, token, token, font_size=font_size)
            continue

        # Bold
        if token.startswith('**') and token.endswith('**'):
            set_run_font(paragraph.add_run(token[2:-2]), font_size, PRIMARY_COLOR, bold=True)
            continue

        # Italic
        if token.startswith('*') and token.endswith('*'):
            set_run_font(paragraph.add_run(token[1:-1]), font_size, default_color, italic=True)
            continue

        # Regular Text
        set_run_font(paragraph.add_run(token), font_size, default_color)


def add_pipe_delimiter(paragraph, spacing="   |   ", font_size=9.5):
    """Helper to render uniform styled pipe separators."""
    run_pipe = paragraph.add_run(spacing)
    set_run_font(run_pipe, font_size=font_size, color=SECONDARY_COLOR, bold=True)


def remove_table_borders(table):
    """Remove visible borders for a clean header layout."""
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        table._tbl.insert(0, tbl_pr)

    tbl_borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        element = OxmlElement(f"w:{edge}")
        element.set(qn("w:val"), "nil")
        tbl_borders.append(element)
    tbl_pr.append(tbl_borders)


def set_table_full_width(table, width_inches: float = RIGHT_MARGIN_POSITION):
    """Force the header table to span the same content width as body text."""
    tbl_pr = table._tbl.tblPr
    if tbl_pr is None:
        tbl_pr = OxmlElement("w:tblPr")
        table._tbl.insert(0, tbl_pr)

    tbl_w = OxmlElement("w:tblW")
    tbl_w.set(qn("w:w"), str(int(width_inches * 1440)))
    tbl_w.set(qn("w:type"), "dxa")
    tbl_pr.append(tbl_w)

    tbl_layout = OxmlElement("w:tblLayout")
    tbl_layout.set(qn("w:type"), "fixed")
    tbl_pr.append(tbl_layout)


def set_cell_margins(cell, top=0, left=0, bottom=0, right=0):
    """Remove default Word cell padding so text aligns with body content."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = OxmlElement("w:tcMar")
    for edge, value in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement(f"w:{edge}")
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")
        tc_mar.append(node)
    tc_pr.append(tc_mar)


def set_cell_width(cell, width_inches: float):
    """Set an explicit cell width in inches."""
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_w = OxmlElement("w:tcW")
    tc_w.set(qn("w:w"), str(int(width_inches * 1440)))
    tc_w.set(qn("w:type"), "dxa")
    tc_pr.append(tc_w)
    cell.width = Inches(width_inches)


def split_contact_items(contact_line: str) -> tuple[list[str], list[str]]:
    """Split contact details so portfolio URLs can sit on their own line."""
    items = [item.strip() for item in contact_line.split("|") if item.strip()]
    primary = []
    secondary = []
    for item in items:
        if re.search(r"https?://", item):
            secondary.append(item)
        else:
            primary.append(item)
    return primary, secondary


def add_contact_items(
    paragraph,
    items: list[str],
    font_size: float = 9.5,
    trailing_pipe: bool = False,
) -> None:
    """Render a list of contact items separated by pipes."""
    for idx, item in enumerate(items):
        add_formatted_text(paragraph, item, font_size=font_size)
        if idx < len(items) - 1:
            add_pipe_delimiter(paragraph, font_size=font_size)

    if trailing_pipe and items:
        add_pipe_delimiter(paragraph, font_size=font_size)


def add_contact_line(paragraph, contact_line, font_size=9.5):
    """Render the pipe-separated contact row."""
    items = [item.strip() for item in contact_line.split("|") if item.strip()]
    add_contact_items(paragraph, items, font_size=font_size)


def add_header_with_qrcode(doc, name: str, contact_line: str, qr_path: str = QR_CODE_PATH):
    """Build a professional header with name/contact left and portfolio QR right."""
    content_width = RIGHT_MARGIN_POSITION
    text_column_width = content_width - QR_COLUMN_WIDTH

    table = doc.add_table(rows=1, cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    remove_table_borders(table)
    set_table_full_width(table, content_width)

    left_cell = table.rows[0].cells[0]
    right_cell = table.rows[0].cells[1]
    set_cell_width(left_cell, text_column_width)
    set_cell_width(right_cell, QR_COLUMN_WIDTH)
    set_cell_margins(left_cell)
    # Small right inset keeps the QR fully inside the printable margin.
    set_cell_margins(right_cell, right=60)
    left_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
    right_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP

    name_paragraph = left_cell.paragraphs[0]
    name_paragraph.paragraph_format.space_before = Pt(0)
    name_paragraph.paragraph_format.space_after = Pt(2)
    set_run_font(name_paragraph.add_run(name), font_size=22, color=PRIMARY_COLOR, bold=True)

    contact_paragraph = left_cell.add_paragraph()
    contact_paragraph.paragraph_format.space_before = Pt(0)
    contact_paragraph.paragraph_format.space_after = Pt(0 if contact_line else 8)

    primary_items, portfolio_items = split_contact_items(contact_line)
    if primary_items:
        add_contact_items(
            contact_paragraph,
            primary_items,
            trailing_pipe=bool(portfolio_items),
        )

    if portfolio_items:
        portfolio_paragraph = left_cell.add_paragraph()
        portfolio_paragraph.paragraph_format.space_before = Pt(1)
        portfolio_paragraph.paragraph_format.space_after = Pt(8)
        add_contact_items(portfolio_paragraph, portfolio_items)
    else:
        contact_paragraph.paragraph_format.space_after = Pt(8)

    if os.path.exists(qr_path):
        qr_paragraph = right_cell.paragraphs[0]
        qr_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        qr_paragraph.paragraph_format.space_before = Pt(0)
        qr_paragraph.paragraph_format.space_after = Pt(4)
        qr_paragraph.add_run().add_picture(qr_path, width=QR_CODE_WIDTH)
    else:
        fallback_paragraph = right_cell.paragraphs[0]
        fallback_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
        set_run_font(
            fallback_paragraph.add_run("Portfolio QR unavailable"),
            font_size=8,
            color=MUTED_COLOR,
            italic=True,
        )


# --- Main Document Builder ---

def build_styled_docx(markdown_text: str, output_docx_filename="tailored_cv.docx"):
    doc = Document()

    # 1. Page Setup
    for section in doc.sections:
        section.top_margin = Inches(MARGIN_INCHES)
        section.bottom_margin = Inches(MARGIN_INCHES)
        section.left_margin = Inches(MARGIN_INCHES)
        section.right_margin = Inches(MARGIN_INCHES)

    style_normal = doc.styles['Normal']
    style_normal.font.name = FONT_FAMILY
    style_normal.font.size = Pt(10)
    style_normal.font.color.rgb = TEXT_COLOR

    lines = markdown_text.split('\n')
    current_section = ""
    pending_name = None
    header_built = False

    for line in lines:
        line_str = line.strip()
        if not line_str:
            continue

        # Header 1: Candidate Name (paired with contact line below)
        if line_str.startswith('# '):
            pending_name = line_str[2:].strip()
            continue

        if (
            pending_name
            and not header_built
            and current_section == ""
            and "|" in line_str
        ):
            add_header_with_qrcode(doc, pending_name, line_str)
            pending_name = None
            header_built = True
            continue

        if pending_name and not header_built:
            add_header_with_qrcode(doc, pending_name, "")
            pending_name = None
            header_built = True

        # Header 2: Section Titles
        elif line_str.startswith('## '):
            current_section = line_str[3:].strip().upper()
            p = doc.add_paragraph()
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(14), Pt(6)
            p.paragraph_format.keep_with_next = True
            
            set_run_font(p.add_run(current_section), font_size=11, color=PRIMARY_COLOR, bold=True)
            apply_bottom_border(p)

        # Header 3: Experience & Education Items
        elif line_str.startswith('### '):
            sub_title = line_str[4:].strip()
            parts = [pt.strip() for pt in sub_title.split('|')]

            if "EDUCATION" in current_section:
                # Top Line: Degree + Date
                p = doc.add_paragraph()
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(8), Pt(2)
                p.paragraph_format.keep_with_next = True
                p.paragraph_format.tab_stops.add_tab_stop(Inches(RIGHT_MARGIN_POSITION), WD_TAB_ALIGNMENT.RIGHT)

                degree = parts[0]
                institution = parts[1] if len(parts) >= 3 else ""
                date_str = parts[-1] if len(parts) >= 2 else ""

                set_run_font(p.add_run(degree), font_size=10.5, color=JOB_TITLE_COLOR, bold=True)
                if date_str:
                    set_run_font(p.add_run(f"\t{date_str}"), font_size=9.5, color=DATE_COLOR)

                # Second Line: Institution Name
                if institution:
                    p_inst = doc.add_paragraph()
                    p_inst.paragraph_format.space_before, p_inst.paragraph_format.space_after = Pt(0), Pt(4)
                    p_inst.paragraph_format.keep_with_next = True
                    set_run_font(p_inst.add_run(institution), font_size=10, color=SECONDARY_COLOR, bold=True)

            else:
                p = doc.add_paragraph()
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(8), Pt(2)
                p.paragraph_format.keep_with_next = True
                p.paragraph_format.tab_stops.add_tab_stop(Inches(RIGHT_MARGIN_POSITION), WD_TAB_ALIGNMENT.RIGHT)

                title = parts[0]
                company = parts[1] if len(parts) >= 3 else ""
                date_str = parts[-1] if len(parts) >= 2 else ""

                set_run_font(p.add_run(title), font_size=10.5, color=JOB_TITLE_COLOR, bold=True)

                if company:
                    set_run_font(p.add_run("   |   "), font_size=10, color=MUTED_COLOR)
                    set_run_font(p.add_run(company), font_size=10, color=SECONDARY_COLOR, bold=True)

                if date_str:
                    set_run_font(p.add_run(f"\t{date_str}"), font_size=9.5, color=DATE_COLOR)

        # Horizontal Rules
        elif line_str.startswith(('---', '***')):
            p = doc.add_paragraph()
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(6), Pt(6)
            apply_bottom_border(p)

        # Bullet Lists
        elif line_str.startswith(('- ', '* ')):
            p = doc.add_paragraph(style='List Bullet')
            p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(1), Pt(3)
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_formatted_text(p, line_str[2:].strip())

        # Standard Paragraphs & Special Inline Sections
        else:
            p = doc.add_paragraph()

            # Header Contact Line (fallback if not already rendered with QR header)
            if current_section == "" and '|' in line_str and not header_built:
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(0), Pt(8)
                add_contact_line(p, line_str)

            # Languages Section
            elif "LANGUAGES" in current_section:
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(3), Pt(4)
                p.paragraph_format.line_spacing = 1.15
                lang_items = line_str.split('|')

                for idx, item in enumerate(lang_items):
                    lang_parts = re.split(r'\s*[\-\u2013\u2014:]\s*', item.strip(), maxsplit=1)
                    if len(lang_parts) == 2:
                        name, level = lang_parts[0].strip(), lang_parts[1].strip().strip('()')
                        set_run_font(p.add_run(name), font_size=10, color=PRIMARY_COLOR, bold=True)
                        set_run_font(p.add_run(" - "), font_size=10, color=MUTED_COLOR)
                        set_run_font(p.add_run(level), font_size=10, color=DATE_COLOR)
                    else:
                        add_formatted_text(p, item.strip())

                    if idx < len(lang_items) - 1:
                        add_pipe_delimiter(p, spacing="    |    ")

            # Technical Skills Section
            elif "SKILL" in current_section:
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2), Pt(5)
                p.paragraph_format.line_spacing = 1.15
                if '|' in line_str:
                    parts = line_str.split('|')
                    for idx, part in enumerate(parts):
                        add_formatted_text(p, part.strip())
                        if idx < len(parts) - 1:
                            add_pipe_delimiter(p)
                else:
                    add_formatted_text(p, line_str)

            # Professional Summary & Body Text
            else:
                p.paragraph_format.space_before, p.paragraph_format.space_after = Pt(2), Pt(6)
                p.paragraph_format.line_spacing = 1.15
                p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                add_formatted_text(p, line_str)

    if pending_name and not header_built:
        add_header_with_qrcode(doc, pending_name, "")

    doc.save(output_docx_filename)
    print(f"Styling completed.")