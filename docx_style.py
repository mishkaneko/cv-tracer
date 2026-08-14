import os
import re
from docx import Document
from docx.shared import Pt, Inches, Mm, RGBColor
from docx.enum.text import WD_TAB_ALIGNMENT, WD_ALIGN_PARAGRAPH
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
# A4 page (210mm x 297mm)
PAGE_WIDTH = Mm(210)
PAGE_HEIGHT = Mm(297)
PAGE_WIDTH_INCHES = 210 / 25.4
MARGIN_INCHES = 0.6
# Usable content width for tables and right-aligned tab stops
RIGHT_MARGIN_POSITION = PAGE_WIDTH_INCHES - (MARGIN_INCHES * 2)
QR_CODE_PATH = os.path.join("data", "portfolio-qrcode.png")
QR_CODE_WIDTH = Inches(0.85)
QR_TEXT_GAP = Inches(0.12)  # space reserved between contact text and QR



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


def split_contact_items(contact_line: str) -> tuple[list[str], list[str]]:
    """Split contact details so the portfolio URL sits on its own line."""
    cleaned = contact_line.strip().strip("|").strip()
    items = [item.strip().strip("|").strip() for item in cleaned.split("|") if item.strip()]
    primary = []
    secondary = []
    for item in items:
        if re.search(r"https?://|portfolio\.surge\.sh", item, re.IGNORECASE):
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
    """Render contact items separated by pipes. Optionally end with a trailing pipe."""
    for idx, item in enumerate(items):
        add_formatted_text(paragraph, item, font_size=font_size)
        if idx < len(items) - 1:
            add_pipe_delimiter(paragraph, font_size=font_size)

    if trailing_pipe and items:
        add_pipe_delimiter(paragraph, font_size=font_size)


def add_contact_line(paragraph, contact_line, font_size=9.5):
    """Render the pipe-separated contact row."""
    items = [item.strip().strip("|").strip() for item in contact_line.split("|") if item.strip()]
    add_contact_items(paragraph, items, font_size=font_size)


def add_floating_right_picture(paragraph, image_path: str, width) -> None:
    """Insert a picture floated to the right margin (LibreOffice + Word)."""
    run = paragraph.add_run()
    inline_shape = run.add_picture(image_path, width=width)
    inline = inline_shape._inline
    drawing = inline.getparent()

    cx = inline.extent.cx
    cy = inline.extent.cy
    doc_pr = inline.docPr
    graphic = inline.graphic

    # wrapSquare + align right keeps contact text on the left and QR flush right.
    anchor = parse_xml(
        f'<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        f'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        f'simplePos="0" relativeHeight="251658240" behindDoc="0" locked="0" '
        f'layoutInCell="1" allowOverlap="0" '
        f'distT="0" distB="{int(QR_TEXT_GAP)}" '
        f'distL="{int(QR_TEXT_GAP)}" distR="0">'
        f'<wp:simplePos x="0" y="0"/>'
        f'<wp:positionH relativeFrom="margin"><wp:align>right</wp:align></wp:positionH>'
        f'<wp:positionV relativeFrom="paragraph"><wp:posOffset>0</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx}" cy="{cy}"/>'
        f'<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        f'<wp:wrapSquare wrapText="left"/>'
        f'<wp:docPr id="{doc_pr.id}" name="{doc_pr.name or "QR"}"/>'
        f'<wp:cNvGraphicFramePr>'
        f'<a:graphicFrameLocks noChangeAspect="1"/>'
        f'</wp:cNvGraphicFramePr>'
        f'</wp:anchor>'
    )
    anchor.append(graphic)
    drawing.replace(inline, anchor)


def add_header_with_qrcode(doc, name: str, contact_line: str, qr_path: str = QR_CODE_PATH):
    """
    Full-width header text with a floating QR at the top-right.

    Avoids a 2-column table so LibreOffice cannot squeeze/wrap the contact line.
    Uses data/portfolio-qrcode.png as-is (no cropping).
    """
    name_paragraph = doc.add_paragraph()
    name_paragraph.paragraph_format.space_before = Pt(0)
    name_paragraph.paragraph_format.space_after = Pt(2)
    # Reserve room so name/contact never collide with the floated QR.
    name_paragraph.paragraph_format.right_indent = QR_CODE_WIDTH + QR_TEXT_GAP

    if os.path.exists(qr_path):
        add_floating_right_picture(name_paragraph, qr_path, QR_CODE_WIDTH)

    set_run_font(
        name_paragraph.add_run(name),
        font_size=22,
        color=PRIMARY_COLOR,
        bold=True,
    )

    primary_items, portfolio_items = split_contact_items(contact_line)

    if primary_items:
        contact_paragraph = doc.add_paragraph()
        contact_paragraph.paragraph_format.space_before = Pt(0)
        contact_paragraph.paragraph_format.space_after = Pt(0 if portfolio_items else 6)
        contact_paragraph.paragraph_format.right_indent = QR_CODE_WIDTH + QR_TEXT_GAP
        # Trailing pipe after github when the portfolio URL follows on line 2.
        add_contact_items(
            contact_paragraph,
            primary_items,
            trailing_pipe=bool(portfolio_items),
        )

    if portfolio_items:
        portfolio_paragraph = doc.add_paragraph()
        portfolio_paragraph.paragraph_format.space_before = Pt(0)
        portfolio_paragraph.paragraph_format.space_after = Pt(6)
        portfolio_paragraph.paragraph_format.right_indent = QR_CODE_WIDTH + QR_TEXT_GAP
        add_contact_items(portfolio_paragraph, portfolio_items)
    elif not os.path.exists(qr_path):
        fallback = doc.add_paragraph()
        fallback.paragraph_format.space_after = Pt(6)
        set_run_font(
            fallback.add_run("Portfolio QR unavailable"),
            font_size=8,
            color=MUTED_COLOR,
            italic=True,
        )


# --- Main Document Builder ---

def build_styled_docx(markdown_text: str, output_docx_filename="tailored_cv.docx"):
    doc = Document()

    # 1. Page Setup — A4
    for section in doc.sections:
        section.page_width = PAGE_WIDTH
        section.page_height = PAGE_HEIGHT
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
    skip_until_index = -1

    def is_portfolio_url_line(text: str) -> bool:
        return bool(
            re.fullmatch(
                r"(https?://\S+|www\.\S+|[\w.-]*portfolio\.surge\.sh\S*)",
                text.strip(),
                flags=re.IGNORECASE,
            )
        )

    for index, line in enumerate(lines):
        if index <= skip_until_index:
            continue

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
            and ("|" in line_str or is_portfolio_url_line(line_str))
        ):
            contact_line = line_str.rstrip().rstrip("|").strip()
            # Merge a following portfolio URL line so we don't need a trailing "|"
            # after github, and so the URL doesn't become a 3rd body line.
            look_ahead = index + 1
            while look_ahead < len(lines):
                next_line = lines[look_ahead].strip()
                if not next_line:
                    look_ahead += 1
                    continue
                if is_portfolio_url_line(next_line):
                    if next_line not in contact_line:
                        contact_line = f"{contact_line} | {next_line}" if contact_line else next_line
                    skip_until_index = look_ahead
                break

            add_header_with_qrcode(doc, pending_name, contact_line)
            pending_name = None
            header_built = True
            continue

        if pending_name and not header_built:
            add_header_with_qrcode(doc, pending_name, "")
            pending_name = None
            header_built = True

        # If a portfolio URL somehow appears after the header was built without it,
        # ignore it rather than rendering a stray third contact line.
        if (
            header_built
            and current_section == ""
            and is_portfolio_url_line(line_str)
        ):
            continue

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