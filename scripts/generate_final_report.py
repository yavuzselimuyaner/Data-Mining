"""Generate the COM4569/CMP4569 Final Project Report (.docx) with full guideline compliance.

Formatting requirements (from Project Guideline 2026-2027 Fall):
- Single .docx file
- Cover page stating project title and team members
- Each step organized into a separate section (Sections 1-6 + References)
- 2.5 cm margins on all sides
- 12-point Times New Roman
- 1.5 line spacing
- Justified alignment for body text
- IEEE numbered citation style ([1], [2], ...)

Includes all completed Task 3 / pilot-sample (N = 1,999) verified results and
clearly highlighted [TODO / TEAMMATE] placeholders for the final 20k-30k dataset
and remaining team tasks (Tasks 1, 2, 4, 5).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

TEMPLATE_DOCX = Path("COM4569-CMP4569-Project Proposal Template.docx")
OUTPUT_DOCX = Path("COM4569-CMP4569-Final_Report_Draft.docx")

# Colors (subtle academic navy + light gray + amber for TODO callouts)
NAVY_HEX = "1B365D"
LIGHT_HEADER_HEX = "E9EEF5"
ZEBRA_HEX = "F7F9FC"
TODO_BG_HEX = "FFF8E7"
TODO_BORDER_HEX = "D97706"
BORDER_HEX = "BFBFBF"
DARK_TEXT = RGBColor(0x11, 0x11, 0x11)
NAVY_RGB = RGBColor(0x1B, 0x36, 0x5D)
TODO_RGB = RGBColor(0x92, 0x40, 0x0E)
MUTED_RGB = RGBColor(0x4B, 0x55, 0x63)


def extract_template_logos() -> tuple[bytes | None, bytes | None]:
    """Extract Ankara University and Engineering Faculty logos from the proposal template."""
    if not TEMPLATE_DOCX.exists():
        return None, None
    with zipfile.ZipFile(TEMPLATE_DOCX) as z:
        names = set(z.namelist())
        img1 = z.read("word/media/image1.jpeg") if "word/media/image1.jpeg" in names else None
        img2 = z.read("word/media/image2.jpeg") if "word/media/image2.jpeg" in names else None
    return img1, img2


def set_cell_shading(cell, fill_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=80, bottom=80, left=110, right=110) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for side, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color: str = BORDER_HEX, sz: str = "4") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def remove_table_borders(table) -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="none"/><w:bottom w:val="none"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/>'
        f'<w:insideH w:val="none"/><w:insideV w:val="none"/>'
        f"</w:tblBorders>"
    )
    tblPr.append(borders)


def prevent_row_split(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def repeat_header_row(row) -> None:
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:tblHeader"))


def add_page_number_footer(section) -> None:
    """Add centered Times New Roman 12pt page number to footer (suppressed on cover page)."""
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)

    run = p.add_run()
    run.font.name = "Times New Roman"
    run.font.size = Pt(12)
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls("w"))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> PAGE </w:instrText>' % nsdecls("w"))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls("w"))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls("w"))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def format_run(run, size: float = 12.0, bold: bool = False, italic: bool = False, color: RGBColor = DARK_TEXT) -> None:
    run.font.name = "Times New Roman"
    run.font.size = Pt(size)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color


def add_body_p(doc: Document, text: str, space_after: float = 6.0, bold_prefix: str | None = None) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        format_run(r_pre, bold=True)
    r = p.add_run(text)
    format_run(r)


def add_bullet_p(doc: Document, bold_prefix: str, text: str, space_after: float = 4.0) -> None:
    p = doc.add_paragraph(style="List Bullet")
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        format_run(r_pre, bold=True)
    r = p.add_run(text)
    format_run(r)


def add_section_heading(doc: Document, title: str, page_break_before: bool = False) -> None:
    if page_break_before:
        doc.add_page_break()
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(12)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    format_run(r, size=12.0, bold=True, color=NAVY_RGB)
    # Subtle bottom rule under major section headings
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:bottom w:val="single" w:sz="6" w:space="2" w:color="{NAVY_HEX}"/>'
        f"</w:pBdr>"
    )
    p._p.get_or_add_pPr().append(pBdr)


def add_subsection_heading(doc: Document, title: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(title)
    format_run(r, size=12.0, bold=True, color=DARK_TEXT)


def add_table_caption(doc: Document, caption: str) -> None:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(8)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(caption)
    format_run(r, size=12.0, bold=True, italic=False, color=DARK_TEXT)


def add_todo_box(doc: Document, owner: str, instruction: str) -> None:
    """Add a clearly visible amber callout box for teammate data/results to be filled in."""
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    cell = tbl.cell(0, 0)
    cell.width = Cm(16.0)
    set_cell_shading(cell, TODO_BG_HEX)
    set_cell_margins(cell, top=100, bottom=100, left=140, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{TODO_BORDER_HEX}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{TODO_BORDER_HEX}"/>'
        f'<w:left w:val="single" w:sz="18" w:space="0" w:color="{TODO_BORDER_HEX}"/>'
        f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{TODO_BORDER_HEX}"/>'
        f"</w:tcBorders>"
    )
    tcPr.append(tcBorders)
    prevent_row_split(tbl.rows[0])

    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.15
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    r1 = p.add_run(f"[TEAMMATE ACTION — {owner}]: ")
    format_run(r1, size=11.0, bold=True, color=TODO_RGB)
    r2 = p.add_run(instruction)
    format_run(r2, size=11.0, italic=True, color=TODO_RGB)

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 1.0


def add_styled_table(
    doc: Document,
    headers: list[str],
    rows: list[list[str]],
    col_widths_cm: list[float] | None = None,
    right_align_cols: set[int] | None = None,
    font_size: float = 10.5,
    bold_cells: set[tuple[int, int]] | None = None,
) -> None:
    right_align_cols = right_align_cols or set()
    bold_cells = bold_cells or set()

    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(table)

    # Header row
    hdr_row = table.rows[0]
    repeat_header_row(hdr_row)
    prevent_row_split(hdr_row)
    for j, text in enumerate(headers):
        cell = hdr_row.cells[j]
        if col_widths_cm:
            cell.width = Cm(col_widths_cm[j])
        set_cell_shading(cell, LIGHT_HEADER_HEX)
        set_cell_margins(cell, top=80, bottom=80, left=80, right=80)
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.line_spacing = 1.15
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        r = p.add_run(text)
        format_run(r, size=font_size, bold=True, color=NAVY_RGB)

    # Data rows
    for i, row_data in enumerate(rows):
        row = table.rows[i + 1]
        prevent_row_split(row)
        bg = ZEBRA_HEX if i % 2 == 1 else None
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            if col_widths_cm:
                cell.width = Cm(col_widths_cm[j])
            if bg:
                set_cell_shading(cell, bg)
            set_cell_margins(cell, top=65, bottom=65, left=80, right=80)
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if j in right_align_cols else WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.15
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            is_bold = (i, j) in bold_cells
            is_todo = "[TODO" in val
            r = p.add_run(val)
            format_run(
                r,
                size=font_size,
                bold=is_bold,
                italic=is_todo,
                color=TODO_RGB if is_todo else DARK_TEXT,
            )

    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)
    spacer.paragraph_format.line_spacing = 1.0


def build_cover_page(doc: Document, img1: bytes | None, img2: bytes | None) -> None:
    """Create a formal academic cover page with Ankara University logos, title, and team table."""
    # Top logo row
    if img1 or img2:
        logo_tbl = doc.add_table(rows=1, cols=3)
        logo_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        remove_table_borders(logo_tbl)
        widths = [Cm(3.2), Cm(9.6), Cm(3.2)]
        for idx, w in enumerate(widths):
            logo_tbl.rows[0].cells[idx].width = w
            logo_tbl.rows[0].cells[idx].vertical_alignment = WD_ALIGN_VERTICAL.CENTER

        if img1:
            p_left = logo_tbl.rows[0].cells[0].paragraphs[0]
            p_left.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p_left.add_run().add_picture(io.BytesIO(img1), width=Cm(2.5))

        p_mid = logo_tbl.rows[0].cells[1].paragraphs[0]
        p_mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_mid.paragraph_format.line_spacing = 1.25
        for line in [
            "ANKARA UNIVERSITY",
            "FACULTY OF ENGINEERING",
            "DEPARTMENT OF COMPUTER ENGINEERING",
        ]:
            r = p_mid.add_run(line + "\n")
            format_run(r, size=12.0, bold=True, color=NAVY_RGB)

        if img2:
            p_right = logo_tbl.rows[0].cells[2].paragraphs[0]
            p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            p_right.add_run().add_picture(io.BytesIO(img2), width=Cm(2.5))

    # Course & Report header
    p_sp = doc.add_paragraph()
    p_sp.paragraph_format.space_before = Pt(36)
    p_sp.paragraph_format.space_after = Pt(6)
    p_sp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sp.paragraph_format.line_spacing = 1.5
    r1 = p_sp.add_run("COM4569 / CMP4569 DATA MINING\n")
    format_run(r1, size=12.0, bold=True, color=NAVY_RGB)
    r2 = p_sp.add_run("2026–2027 Fall Semester\n")
    format_run(r2, size=12.0, bold=False, color=MUTED_RGB)
    r3 = p_sp.add_run("TERM PROJECT FINAL REPORT")
    format_run(r3, size=12.0, bold=True, color=DARK_TEXT)

    # Project Title box
    title_tbl = doc.add_table(rows=1, cols=1)
    title_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tcell = title_tbl.cell(0, 0)
    tcell.width = Cm(15.6)
    set_cell_shading(tcell, LIGHT_HEADER_HEX)
    set_cell_margins(tcell, top=180, bottom=180, left=180, right=180)
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="12" w:space="0" w:color="{NAVY_HEX}"/>'
        f'<w:bottom w:val="single" w:sz="12" w:space="0" w:color="{NAVY_HEX}"/>'
        f'<w:left w:val="none"/><w:right w:val="none"/>'
        f"</w:tcBorders>"
    )
    tcell._tc.get_or_add_tcPr().append(tcBorders)
    tp = tcell.paragraphs[0]
    tp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    tp.paragraph_format.line_spacing = 1.5
    tp.paragraph_format.space_before = Pt(0)
    tp.paragraph_format.space_after = Pt(0)
    tr = tp.add_run("Predicting CVSS v3.1 Severity from CVE Descriptions Using Text Mining and Classification")
    format_run(tr, size=12.0, bold=True, color=NAVY_RGB)

    # Team Members section on cover page
    p_tm = doc.add_paragraph()
    p_tm.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_tm.paragraph_format.space_before = Pt(30)
    p_tm.paragraph_format.space_after = Pt(8)
    p_tm.paragraph_format.line_spacing = 1.5
    rtm = p_tm.add_run("Team Members")
    format_run(rtm, size=12.0, bold=True, color=NAVY_RGB)

    team_headers = ["Student ID", "Name Surname", "Dept.", "Assigned Project Responsibilities"]
    team_rows = [
        ["22290114", "Selahattin Duman", "COM", "Data collection (NVD API/feeds, inclusion rules, stratified sampling)"],
        ["20291259", "Berk Sevil", "COM", "Data cleaning and text preprocessing (missing CWEs, text cleaning tests)"],
        ["21290513", "Yavuz Selim Uyaner", "COM", "Text representation (TF-IDF) and Information Gain feature selection in WEKA"],
        ["19290802", "Eren Çoban", "COM", "Classification experiments (NBM, SMO, Random Forest, ZeroR, class weighting)"],
        ["22290884", "Haluk Baran Akbulut", "COM", "Evaluation, CVSS/CWE domain error analysis, final report & demo coordination"],
    ]
    add_styled_table(
        doc,
        team_headers,
        team_rows,
        col_widths_cm=[2.4, 3.6, 1.3, 8.7],
        font_size=10.5,
    )

    # Submission date
    p_date = doc.add_paragraph()
    p_date.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_date.paragraph_format.space_before = Pt(36)
    p_date.paragraph_format.space_after = Pt(0)
    p_date.paragraph_format.line_spacing = 1.5
    rd = p_date.add_run("Ankara, Turkey\nDecember 13, 2026")
    format_run(rd, size=12.0, bold=False, color=MUTED_RGB)


def build_report() -> None:
    doc = Document()

    # Configure default style: 12pt Times New Roman, 1.5 line spacing, justified
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(12)
    normal.font.color.rgb = DARK_TEXT
    normal.paragraph_format.line_spacing = 1.5
    normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    # Margins: 2.5 cm on all sides (Guideline requirement)
    section = doc.sections[0]
    section.page_width = Cm(21.0)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.5)
    section.bottom_margin = Cm(2.5)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)
    add_page_number_footer(section)

    img1, img2 = extract_template_logos()
    build_cover_page(doc, img1, img2)

    # =========================================================================
    # SECTION 1. INTRODUCTION AND RELATED WORK (10 points)
    # =========================================================================
    add_section_heading(doc, "1. Introduction and Related Work", page_break_before=True)

    add_subsection_heading(doc, "1.1 Project Objective and Significance")
    add_body_p(
        doc,
        "Software vulnerabilities are disclosed at a rapidly growing pace each year, placing heavy operational pressure on "
        "security analysts who must prioritize patching and remediation efforts. The Common Vulnerability Scoring System "
        "(CVSS) v3.1 provides a standardized framework for quantifying vulnerability severity into qualitative tiers "
        "(Low, Medium, High, and Critical) [6]. However, manually assigning CVSS scores to newly published Common "
        "Vulnerabilities and Exposures (CVE) records in the NIST National Vulnerability Database (NVD) [5] is "
        "time-consuming, creates triage delays between initial disclosure and official scoring, and can introduce "
        "analyst-dependent subjectivity. The objective of this project is to design, implement, and evaluate supervised "
        "text-mining classification models that predict the CVSS v3.1 base severity level of a vulnerability using only "
        "its unstructured English textual description. By systematically comparing classical text classification algorithms "
        "against a majority-class baseline in WEKA [7] and quantifying the impact of Information Gain feature selection "
        "inside leak-free cross-validation folds, this study demonstrates a transparent, computationally lightweight "
        "decision-support pipeline for early vulnerability triage.",
    )

    add_subsection_heading(doc, "1.2 Related Work")
    add_body_p(
        doc,
        "Khazaei et al. [1] investigated automated CVSS score prediction using vulnerability records collected from the "
        "NVD and the Open Source Vulnerability Database (OSVDB). For preprocessing and representation, the authors "
        "applied standard text-mining steps including tokenization, stop-word removal, stemming, and TF-IDF weighting "
        "coupled with dimensionality reduction to transform unstructured vulnerability descriptions into numerical feature "
        "vectors. They evaluated three data mining and soft-computing techniques—Support Vector Machines (SVM), Random "
        "Forest, and fuzzy inference systems—to map description features to CVSS severity scores. Their experimental "
        "results showed that the fuzzy system achieved performance comparable to, and in several configurations higher "
        "than, SVM and Random Forest, confirming that textual CVE descriptions carry strong predictive signal for "
        "severity estimation without relying on manually curated exploitability metrics.",
    )
    add_body_p(
        doc,
        "Han et al. [2] addressed vulnerability severity prediction directly from textual CVE descriptions alone, "
        "compiling a dataset of NVD vulnerability entries labeled with qualitative severity classes. Rather than relying "
        "on hand-engineered bag-of-words features, their preprocessing pipeline cleaned the text and represented tokens "
        "using dense continuous word embeddings learned via Word2Vec. As their core modeling technique, they designed a "
        "one-layer Convolutional Neural Network (CNN) capable of capturing local phrase-level vulnerability patterns "
        "(such as buffer overflow or remote code execution n-grams) across variable-length descriptions. Their CNN "
        "outperformed traditional bag-of-words baselines and multi-class SVM models in both accuracy and F1-score, "
        "highlighting the value of discriminative local lexical cues in severity classification.",
    )
    add_body_p(
        doc,
        "Shahid and Debar [3] proposed CVSS-BERT, an explainable natural language processing approach evaluated on "
        "45,926 NVD vulnerability records published between 2018 and 2020. Instead of predicting the aggregate severity "
        "class directly, their preprocessing tokenized raw CVE descriptions with a subword WordPiece tokenizer for "
        "transformer input and decomposed the task into separate classification sub-problems for each of the eight CVSS "
        "v3.1 base metrics (such as Attack Vector, Privileges Required, and Confidentiality Impact). Fine-tuning "
        "pre-trained BERT classifiers per metric and computing the final numeric score via the official CVSS formula, "
        "they achieved between 83.8% and 96.1% accuracy across individual base metrics and a Mean Absolute Error (MAE) "
        "of 0.73 on the resulting base score, while providing token-level attribution explanations.",
    )
    add_body_p(
        doc,
        "More recently, Bonhomme and Dulaunoy [4] introduced VLAI, a large-scale automated vulnerability severity "
        "classifier trained on over 600,000 vulnerability records aggregated from multiple public security advisories "
        "and NVD feeds. Their preprocessing unified heterogeneous description texts across sources and encoded them "
        "with byte-level BPE tokenization for a pre-trained RoBERTa backbone. Fine-tuning RoBERTa directly on the "
        "four-class severity classification task (Low, Medium, High, Critical), they reported an overall accuracy of "
        "82.8%. Because these prior studies differ substantially in dataset size, time periods, target definitions, and "
        "computational budgets, their reported accuracies are treated as broader literature context rather than direct "
        "head-to-head benchmarks for our classical WEKA TF-IDF pipeline.",
    )

    # =========================================================================
    # SECTION 2. PROBLEM DEFINITION AND DATA MINING ALGORITHMS (20 points)
    # =========================================================================
    add_section_heading(doc, "2. Problem Definition and Data Mining Algorithms")

    add_subsection_heading(doc, "2.1 Task Definition")
    add_body_p(
        doc,
        "We formulate CVSS v3.1 severity prediction as a supervised multi-class text classification problem. Given an "
        "unstructured English vulnerability description d_i associated with a CVE entry, the objective is to learn a "
        "mapping function f(d_i) -> y_i, where the discrete class label y_i belongs to the four-class set "
        "{Low, Medium, High, Critical} corresponding to NVD's official CVSS v3.1 base severity ratings. In the main "
        "experiment, only the textual description attribute is provided to the classifiers so that the model reflects "
        "realistic early-triage conditions before structured CVSS vectors or numeric scores exist. To avoid target "
        "leakage, both the numeric CVSS baseScore and the CVSS vectorString are strictly excluded from the feature space.",
    )
    add_body_p(
        doc,
        "Because NVD vulnerability severities are naturally skewed—with Medium and High accounting for over 80% of "
        "records and Low representing fewer than 2%—overall accuracy alone can obscure poor minority-class detection. "
        "Therefore, we evaluate all models using both overall Accuracy (%) and unweighted Macro F1-score as our primary "
        "imbalance-sensitive metric, complemented by Cohen's Kappa, per-class Recall and F1-score, ROC Area, and "
        "confusion matrices. In addition to the main description-only experiment, our experimental plan includes a "
        "secondary experiment adding the categorical Common Weakness Enumeration identifier (CWE ID) as an auxiliary "
        "feature, a class-weighting comparison to address minority-class recall, and an optional temporal split "
        "(training on 2019–2022 CVEs and testing on 2023 CVEs) to assess robustness against vulnerability concept drift.",
    )

    add_subsection_heading(doc, "2.2 Selected Data Mining Algorithms")
    add_body_p(
        doc,
        "To compare diverse inductive biases on high-dimensional sparse text representations within WEKA 3.8.6 [7], we "
        "selected three distinct supervised classification families alongside a standard no-skill baseline:",
    )
    add_bullet_p(
        doc,
        "ZeroR (Majority-Class Baseline): ",
        "ZeroR ignores all input features and predicts the most frequent class in the training fold (Medium). It "
        "establishes the minimum accuracy and Macro F1 floor that any informative text-mining classifier must beat.",
    )
    add_bullet_p(
        doc,
        "Multinomial Naive Bayes (NaiveBayesMultinomial): ",
        "A generative probabilistic classifier tailored to word-count and TF-IDF document vectors. Assuming conditional "
        "independence of term occurrences given the severity class, it estimates class priors and smoothed multinomial "
        "term likelihoods. Multinomial Naive Bayes is computationally fast, scales linearly with vocabulary size, and "
        "often achieves strong recall on rare classes by aggregating weak lexical evidence across all tokens.",
    )
    add_bullet_p(
        doc,
        "Support Vector Machine with Linear Kernel (SMO): ",
        "WEKA's Sequential Minimal Optimization (SMO) algorithm trains a maximum-margin linear Support Vector Machine "
        "using L2 regularization, extending naturally to four severity classes via pairwise (one-vs-one) binary "
        "classifiers. Linear SVMs are well-established benchmarks for sparse high-dimensional TF-IDF text spaces because "
        "margin maximization prevents overfitting even when the number of features approaches or exceeds the sample size.",
    )
    add_bullet_p(
        doc,
        "Random Forest (RandomForest): ",
        "An ensemble of bagged decision trees (configured with 100 trees, -I 100) that introduces additional diversity "
        "by sampling a random subset of candidate features at each split. Unlike linear models, Random Forest can "
        "capture non-linear co-occurrence interactions between vulnerability terms (e.g., combining attack vector and "
        "impact keywords), though tree ensembles can be sensitive to noisy, uninformative sparse features—making "
        "feature selection particularly consequential for this model family.",
    )

    # =========================================================================
    # SECTION 3. DATA OVERVIEW (10 points)
    # =========================================================================
    add_section_heading(doc, "3. Data Overview")

    add_body_p(
        doc,
        "The dataset is sourced from the NIST National Vulnerability Database (NVD) public JSON feeds and REST API 2.0 "
        "(https://nvd.nist.gov/vuln/data-feeds) [5]. We focus on CVE records published between 2019 and 2023 that "
        "contain a non-empty English description and an official Primary CVSS v3.1 assessment issued by nvd@nist.gov. "
        "Assessments from earlier CVSS versions (v2.0 or v3.0) and secondary CNA-only scores are not substituted, and "
        "records with a baseSeverity of None (score 0.0) are excluded. Following cleaning, a stratified random sample "
        "is drawn with a fixed random seed to preserve the authentic class distribution while keeping WEKA "
        "cross-validation computationally tractable.",
    )

    add_table_caption(doc, "Table 1. Dataset Attributes, Types, and Modeling Roles")
    add_styled_table(
        doc,
        ["Attribute Name", "Data Type", "Description", "Role in Experiments"],
        [
            ["description", "String (free text)", "Official English NVD vulnerability description.", "Primary input feature (Main experiment)"],
            ["cwe_id", "Nominal", "Common Weakness Enumeration category (e.g., CWE-79, CWE-89).", "Auxiliary input (Secondary experiment only)"],
            ["cve_id", "String", "Unique CVE identifier (e.g., CVE-2021-44228).", "Tracking / deduplication (Excluded from models)"],
            ["published_year", "Numeric", "Publication year (2019–2023).", "Tracking / optional temporal split (Excluded)"],
            ["baseSeverity", "Nominal (4 classes)", "CVSS v3.1 qualitative severity: Low (0.1–3.9), Medium (4.0–6.9), High (7.0–8.9), Critical (9.0–10.0).", "Target class attribute"],
            ["baseScore, vectorString", "Numeric / String", "Official CVSS v3.1 numeric score and metric vector.", "Excluded strictly to prevent target leakage"],
        ],
        col_widths_cm=[3.2, 2.5, 5.8, 4.5],
        font_size=10.0,
    )

    add_body_p(
        doc,
        "Table 2 summarizes the class distribution of the verified 1,999-record stratified pilot sample drawn from "
        "5,000 raw 2019–2023 NVD records (3,648 eligible after filtering, seed = 42), alongside placeholder columns "
        "for the final 20,000–30,000-record team dataset. As expected in operational NVD data, the target variable is "
        "strongly imbalanced: Medium (45.37%) and High (36.52%) dominate, Critical represents 16.36%, and Low is a "
        "severe minority class at only 1.75%.",
    )

    add_table_caption(doc, "Table 2. CVSS v3.1 Target Class Distribution (Pilot Sample vs. Final Team Dataset)")
    add_styled_table(
        doc,
        ["Severity Class", "CVSS v3.1 Score Range", "Pilot Count (N=1,999)", "Pilot Share (%)", "Final Count [TODO]", "Final Share (%) [TODO]"],
        [
            ["Low", "0.1 – 3.9", "35", "1.75%", "[TODO: count]", "[TODO: %]"],
            ["Medium", "4.0 – 6.9", "907", "45.37%", "[TODO: count]", "[TODO: %]"],
            ["High", "7.0 – 8.9", "730", "36.52%", "[TODO: count]", "[TODO: %]"],
            ["Critical", "9.0 – 10.0", "327", "16.36%", "[TODO: count]", "[TODO: %]"],
            ["Total", "0.1 – 10.0", "1,999", "100.00%", "[TODO: 20k–30k]", "100.00%"],
        ],
        col_widths_cm=[2.3, 2.8, 2.7, 2.4, 2.9, 2.9],
        right_align_cols={2, 3, 4, 5},
        font_size=10.0,
        bold_cells={(4, 0), (4, 2), (4, 3), (4, 4), (4, 5)},
    )

    add_todo_box(
        doc,
        "Selahattin Duman (Task 1 — Data Collection)",
        "Replace the [TODO] columns in Table 2 with the exact raw record count, eligible record count after filtering, "
        "per-year counts (2019–2023), and final stratified sample size (20,000–30,000 records) produced by the full "
        "NVD collection script. Once finalized, remove the pilot-only caveats in Sections 3–5.",
    )

    # =========================================================================
    # SECTION 4. DATA PREPARATION (20 points)
    # =========================================================================
    add_section_heading(doc, "4. Data Preparation")

    add_subsection_heading(doc, "4.1 Data Preprocessing and Cleaning")
    add_body_p(
        doc,
        "Raw NVD JSON feeds contain several data quality issues—including missing values, ineligible records, "
        "near-duplicate entries, textual noise, and length outliers—that must be systematically detected and resolved "
        "prior to vectorization. Our Python preprocessing pipeline inspects and handles each issue as follows:",
    )
    add_bullet_p(
        doc,
        "Rejected and Ineligible Records: ",
        "CVEs that were withdrawn or rejected do not describe valid vulnerabilities. These are detected programmatically "
        "by checking vulnStatus == 'Rejected' as well as description prefixes such as '** REJECT **' and 'Rejected "
        "reason:'. Records lacking a non-empty English ('en') description or lacking a Primary nvd@nist.gov CVSS v3.1 "
        "assessment (or rated None) are similarly flagged and excluded. In our 5,000-record pilot pull, 1,352 records "
        "(27.04%) were filtered out by these eligibility rules, leaving 3,648 clean candidates.",
    )
    add_bullet_p(
        doc,
        "Duplicate Records: ",
        "Duplicate entries can inflate cross-validation scores if identical descriptions appear in both training and "
        "test folds. Exact ID duplicates are detected using a seen-ID set on cve_id, and exact/near-duplicate "
        "descriptions are audited via normalized text hashing during cleaning.",
    )
    add_bullet_p(
        doc,
        "Missing and Generic CWE Values: ",
        "While description and baseSeverity have zero missing values after eligibility filtering, the auxiliary cwe_id "
        "field frequently contains missing values or NVD placeholder tags ('NVD-CWE-noinfo' and 'NVD-CWE-Other'). "
        "These are detected via frequency profiling in Python/WEKA and mapped to an explicit 'Unknown/Other' nominal "
        "category for the secondary experiment rather than dropping valid records.",
    )
    add_bullet_p(
        doc,
        "Textual Leakage, Noise, and Length Outliers: ",
        "Some CVE descriptions embed reference URLs or explicit CVSS score/vector strings (e.g., 'CVSS:3.1/AV:N/...') "
        "that would act as direct target leakage. These are detected via regular-expression matching and stripped. "
        "Text is lowercased and normalized for whitespace, while semantically critical negation terms such as 'not' "
        "and 'without' (which distinguish authenticated vs. unauthenticated attacks) are deliberately preserved. "
        "Extremely short or unusually long descriptions (length outliers) are detected via token-count summary "
        "statistics (percentiles and interquartile range) to verify that no malformed or truncated records remain.",
    )

    add_todo_box(
        doc,
        "Berk Sevil (Task 2 — Data Cleaning & Text Preprocessing)",
        "Insert (1) the exact cleaning breakdown on the full dataset (counts of rejected, missing-CVSS v3.1, duplicate, "
        "and missing/NVD-CWE-noinfo records, plus description length outlier statistics) and (2) the stop-word removal "
        "and stemming ablation results (comparing NullStemmer/NullStopwords vs. Snowball/Lovins stemmer and Rainbow "
        "stopwords) justifying the final preprocessing choice.",
    )

    add_subsection_heading(doc, "4.2 Text Representation and Feature Selection")
    add_body_p(
        doc,
        "To convert cleaned CVE descriptions into numerical feature vectors without introducing data leakage during "
        "10-fold stratified cross-validation (-x 10 -s 1), we implemented a strictly nested meta-classifier pipeline in "
        "WEKA 3.8.6 [7]. Computing global Inverse Document Frequency (IDF) weights or supervised feature rankings on the "
        "full dataset before splitting would leak test-fold term statistics and labels into training. Therefore, every "
        "model is wrapped inside weka.classifiers.meta.FilteredClassifier:",
    )
    add_bullet_p(
        doc,
        "Text Representation (TF-IDF): ",
        "The filter is configured as weka.filters.unsupervised.attribute.StringToWordVector with a fixed vocabulary "
        "limit of 2,000 terms (-W 2000), word counts (-C), logarithmic Term Frequency transformation (-T, "
        "log(1 + f_ij)), Inverse Document Frequency weighting (-I, f_ij * log(N / df_i)), lowercasing (-L), minimum "
        "term frequency of 2 (-M 2, removing hapax legomena), no document-length normalization (-N 0), WordTokenizer, "
        "NullStemmer, and Null stopwords handler.",
    )
    add_bullet_p(
        doc,
        "Feature Selection (Information Gain): ",
        "For feature-selected runs, the base classifier inside FilteredClassifier is further wrapped inside "
        "weka.classifiers.meta.AttributeSelectedClassifier using InfoGainAttributeEval (-E) and Ranker (-S) to retain "
        "the top-k terms (k = 1000, 500, and 200). Information Gain measures the expected reduction in class entropy "
        "H(Y) achieved by observing term t: IG(Y, t) = H(Y) - H(Y | t). In each CV fold, WEKA fits StringToWordVector "
        "on the 9 training folds, transforms both train and test folds, and then computes InfoGain rankings exclusively "
        "on the transformed training fold before training the base classifier.",
    )

    add_body_p(
        doc,
        "To inspect the domain relevance of the selected features qualitatively, Table 3 reports the top-20 terms "
        "ranked by Information Gain on the pilot sample (used purely for interpretability; all reported CV metrics "
        "computed Information Gain strictly inside each training fold). The highest-ranked terms align directly with "
        "CVSS v3.1 semantics: cross-site scripting indicators ('xss', 'scripting', 'cross-site', 'reflected', 'stored') "
        "strongly characterize Medium vulnerabilities, whereas 'sql', 'injection', 'buffer', 'code', 'execute', "
        "'privilege', 'commands', 'elevation', and 'corruption' separate High and Critical vulnerabilities, and 'local' "
        "signals a constrained attack vector.",
    )

    add_table_caption(doc, "Table 3. Top-20 Terms Ranked by Information Gain (Pilot Sample Inspection)")
    add_styled_table(
        doc,
        ["Rank", "InfoGain", "Term", "Rank", "InfoGain", "Term"],
        [
            ["1", "0.1360", "xss", "11", "0.0311", "phpkb"],
            ["2", "0.1015", "scripting", "12", "0.0311", "chadha"],
            ["3", "0.0762", "cross-site", "13", "0.0311", "multi-language"],
            ["4", "0.0572", "injection", "14", "0.0303", "execute"],
            ["5", "0.0535", "reflected", "15", "0.0296", "local"],
            ["6", "0.0509", "sql", "16", "0.0289", "html"],
            ["7", "0.0376", "stored", "17", "0.0277", "handles"],
            ["8", "0.0376", "buffer", "18", "0.0263", "commands"],
            ["9", "0.0375", "code", "19", "0.0246", "elevation"],
            ["10", "0.0315", "privilege", "20", "0.0243", "corruption"],
        ],
        col_widths_cm=[1.5, 2.2, 4.3, 1.5, 2.2, 4.3],
        right_align_cols={0, 1, 3, 4},
        font_size=10.0,
    )

    # =========================================================================
    # SECTION 5. RESULTS (20 points)
    # =========================================================================
    add_section_heading(doc, "5. Results")

    add_subsection_heading(doc, "5.1 Model Selection, Training, and Evaluation Setup")
    add_body_p(
        doc,
        "All classification experiments were executed in WEKA 3.8.6 using identical stratified 10-fold cross-validation "
        "splits (-x 10 -s 1) to guarantee a fair, paired comparison across algorithms and feature subsets. ZeroR served "
        "as the baseline, while NaiveBayesMultinomial, SMO (linear kernel, default C = 1.0), and RandomForest "
        "(100 trees, -I 100) were each evaluated under four feature configurations: All TF-IDF features (W = 2000) "
        "versus Top-1000, Top-500, and Top-200 Information Gain selected features. Because the final 20,000–30,000-record "
        "team dataset is currently being finalized, Table 4 presents the complete verified results obtained on the "
        "1,999-record stratified NVD pilot sample (reproducible via scripts/run_task3_experiments.py). Once the final "
        "ARFF file is delivered, re-running the exact same script will populate the full-dataset results directly.",
    )

    add_subsection_heading(doc, "5.2 Comparison of All Features vs. Information Gain Selected Features")
    add_table_caption(
        doc,
        "Table 4. 10-Fold Stratified Cross-Validation Results: All TF-IDF Features vs. Top-k InfoGain (Pilot Sample, N = 1,999)",
    )
    add_styled_table(
        doc,
        [
            "Classifier",
            "Feature Set",
            "Acc (%)",
            "Macro F1",
            "Kappa",
            "Low F1",
            "Med F1",
            "High F1",
            "Crit F1",
            "Time (s)",
        ],
        [
            ["ZeroR", "Baseline (None)", "45.37", "0.1560", "0.0000", "0.000", "0.624", "0.000", "0.000", "0.08"],
            ["NaiveBayesMultinomial", "All TF-IDF (W=2000)", "64.03", "0.5343", "0.4329", "0.286", "0.738", "0.583", "0.530", "1.74"],
            ["NaiveBayesMultinomial", "Top-1000 InfoGain", "61.68", "0.5018", "0.4009", "0.214", "0.716", "0.576", "0.501", "19.05"],
            ["NaiveBayesMultinomial", "Top-500 InfoGain", "62.38", "0.5128", "0.4065", "0.247", "0.717", "0.583", "0.504", "19.31"],
            ["NaiveBayesMultinomial", "Top-200 InfoGain", "61.53", "0.4920", "0.3890", "0.225", "0.716", "0.582", "0.445", "18.30"],
            ["SMO (Linear SVM)", "All TF-IDF (W=2000)", "67.88", "0.5430", "0.4887", "0.196", "0.770", "0.621", "0.585", "21.45"],
            ["SMO (Linear SVM)", "Top-1000 InfoGain", "67.38", "0.5305", "0.4812", "0.148", "0.755", "0.633", "0.586", "30.36"],
            ["SMO (Linear SVM)", "Top-500 InfoGain", "67.33", "0.5058", "0.4711", "0.082", "0.759", "0.630", "0.552", "28.32"],
            ["SMO (Linear SVM)", "Top-200 InfoGain", "67.83", "0.4938", "0.4711", "0.049", "0.771", "0.610", "0.545", "26.69"],
            ["RandomForest (-I 100)", "All TF-IDF (W=2000)", "69.68", "0.5357", "0.5008", "0.140", "0.776", "0.644", "0.583", "65.41"],
            ["RandomForest (-I 100)", "Top-1000 InfoGain", "69.94", "0.5540", "0.5123", "0.178", "0.771", "0.663", "0.604", "55.48"],
            ["RandomForest (-I 100)", "Top-500 InfoGain", "70.84", "0.5460", "0.5268", "0.130", "0.782", "0.675", "0.597", "43.97"],
            ["RandomForest (-I 100)", "Top-200 InfoGain", "69.78", "0.5370", "0.5108", "0.122", "0.778", "0.655", "0.593", "34.27"],
        ],
        col_widths_cm=[3.2, 2.9, 1.25, 1.35, 1.25, 1.15, 1.2, 1.2, 1.2, 1.3],
        right_align_cols={2, 3, 4, 5, 6, 7, 8, 9},
        font_size=8.5,
        bold_cells={(1, 5), (10, 3), (10, 8), (11, 2), (11, 4), (11, 6), (11, 7)},
    )

    add_body_p(
        doc,
        "Three clear patterns emerge from Table 4. First, every text-mining model substantially outperforms the ZeroR "
        "baseline (45.37% accuracy, 0.1560 Macro F1), gaining between +16.2 and +25.5 percentage points in accuracy "
        "and nearly quadrupling Macro F1. Second, the effect of Information Gain feature selection depends strongly on "
        "the model family: Random Forest benefits consistently from feature pruning—achieving the highest overall "
        "Accuracy (70.84%) and Kappa (0.5268) at Top-500 InfoGain, the highest overall Macro F1 (0.5540) and Critical "
        "F1 (0.604) at Top-1000 InfoGain, and cutting CV runtime nearly in half at Top-200 (34.27 s vs. 65.41 s) while "
        "still beating its All-Features score. Conversely, SMO (Linear SVM) and NaiveBayesMultinomial achieve their "
        "best Macro F1 with All TF-IDF features (0.5430 and 0.5343, respectively), because aggressive pruning removes "
        "rare tokens that help identify the 1.75% Low minority class (SMO's Low F1 drops from 0.196 to 0.049 at k=200). "
        "Notably, NaiveBayesMultinomial achieves the highest Low F1 (0.286, Recall 0.371) in just 1.74 seconds.",
    )

    add_body_p(
        doc,
        "Table 5 presents the 10-fold CV confusion matrix of the highest-accuracy model (RandomForest with Top-500 "
        "InfoGain; weighted ROC Area = 0.865). Most misclassifications occur between adjacent severity tiers—chiefly "
        "Medium vs. High (162 Medium predicted as High; 163 High predicted as Medium) and Critical vs. High (119 "
        "Critical predicted as High)—while extreme errors such as Low predicted as Critical (1 instance) or Critical "
        "predicted as Low (1 instance) are exceedingly rare. This ordinal error structure indicates that the classifier "
        "captures genuine severity gradients even when boundary cases remain ambiguous from text alone.",
    )

    add_table_caption(
        doc,
        "Table 5. Confusion Matrix of Best-Accuracy Model: RandomForest + Top-500 InfoGain (Pilot Sample, N = 1,999)",
    )
    add_styled_table(
        doc,
        ["Actual \\ Predicted", "Low", "Medium", "High", "Critical", "Total", "Recall"],
        [
            ["Low", "3", "22", "9", "1", "35", "0.086"],
            ["Medium", "5", "730", "162", "10", "907", "0.805"],
            ["High", "2", "163", "520", "45", "730", "0.712"],
            ["Critical", "1", "44", "119", "163", "327", "0.498"],
        ],
        col_widths_cm=[3.4, 1.8, 2.2, 2.2, 2.2, 2.1, 2.1],
        right_align_cols={1, 2, 3, 4, 5, 6},
        font_size=10.0,
        bold_cells={(0, 1), (1, 2), (2, 3), (3, 4)},
    )

    add_subsection_heading(doc, "5.3 Class Weighting and Secondary Experiments (Full-Dataset Extensions)")
    add_todo_box(
        doc,
        "Eren Çoban (Task 4 — Classification & Class Weighting)",
        "Re-run Table 4 on the final 20,000–30,000-record dataset using scripts/run_task3_experiments.py (and optional "
        "J48 if included). Then populate Table 6 below comparing Natural Class Distribution vs. Class-Weighted training "
        "(WEKA ClassBalancer or CostSensitiveClassifier inside FilteredClassifier) to quantify gains in Low-class "
        "Recall and Macro F1.",
    )

    add_table_caption(doc, "Table 6. Natural Distribution vs. Class-Weighted Training Comparison [Full Dataset]")
    add_styled_table(
        doc,
        ["Classifier (Best Feature Set)", "Weighting Scheme", "Accuracy (%)", "Macro F1", "Low Recall", "Low F1"],
        [
            ["NaiveBayesMultinomial", "Natural Distribution", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
            ["NaiveBayesMultinomial", "Class-Weighted", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
            ["SMO (Linear SVM)", "Natural Distribution", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
            ["SMO (Linear SVM)", "Class-Weighted", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
            ["RandomForest (-I 100)", "Natural Distribution", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
            ["RandomForest (-I 100)", "Class-Weighted", "[TODO]", "[TODO]", "[TODO]", "[TODO]"],
        ],
        col_widths_cm=[4.2, 3.4, 2.2, 2.1, 2.1, 2.0],
        right_align_cols={2, 3, 4, 5},
        font_size=10.0,
    )

    add_todo_box(
        doc,
        "Haluk Baran Akbulut (Task 5 — Secondary Experiments & Error Analysis)",
        "Populate Table 7 with the secondary experiment comparing Description-only vs. Description + CWE ID (and, if "
        "completed, the 2019–2022 train / 2023 test temporal split). Add 1–2 paragraphs summarizing the quantitative "
        "impact of CWE ID and concrete examples of CVSS/CWE misclassification cases.",
    )

    add_table_caption(doc, "Table 7. Secondary Experiment: Description Only vs. Description + CWE ID (and Temporal Split)")
    add_styled_table(
        doc,
        ["Experimental Setup", "Best Classifier", "Accuracy (%)", "Macro F1", "Kappa", "Notes"],
        [
            ["Main: Description only (10-fold CV)", "[TODO]", "[TODO]", "[TODO]", "[TODO]", "Baseline text-only setup"],
            ["Secondary: Description + CWE ID (10-fold CV)", "[TODO]", "[TODO]", "[TODO]", "[TODO]", "Impact of weakness type"],
            ["Temporal Split (Train 2019–2022, Test 2023)", "[TODO]", "[TODO]", "[TODO]", "[TODO]", "Optional drift check"],
        ],
        col_widths_cm=[4.8, 2.8, 2.0, 2.0, 1.8, 2.6],
        right_align_cols={2, 3, 4},
        font_size=9.5,
    )

    # =========================================================================
    # SECTION 6. DISCUSSION AND CONCLUSION (10 points)
    # =========================================================================
    add_section_heading(doc, "6. Discussion and Conclusion")

    add_subsection_heading(doc, "6.1 Significance, Most Suitable Algorithm, and Comparison with Previous Studies")
    add_body_p(
        doc,
        "Across our comparative experiments, Random Forest paired with Information Gain feature selection (Top-500 for "
        "maximum Accuracy at 70.84% and Top-1000 for maximum Macro F1 at 0.5540) emerges as the most suitable overall "
        "algorithm for predicting CVSS v3.1 severity from TF-IDF representations of CVE descriptions. Pruning noisy, "
        "low-information terms reduces split variance across decision trees while simultaneously cutting cross-validation "
        "runtime by 15%–48%. Linear SVM (SMO) with All TF-IDF features (67.88% Accuracy, 0.5430 Macro F1) provides a "
        "strong second option with balanced recall across Medium, High, and Critical, whereas Multinomial Naive Bayes "
        "(64.03% Accuracy, 1.74 s runtime) is preferable when rapid prototyping or higher minority-class (Low) recall is "
        "prioritized.",
    )
    add_body_p(
        doc,
        "Placing our findings in the context of the literature reviewed in Section 1.2, our classical TF-IDF + Random "
        "Forest pipeline reaches ~70.8% accuracy on a 1,999-record pilot sample (expected to improve further on the "
        "full 20,000–30,000-record dataset), compared to 82.8% reported by Bonhomme and Dulaunoy [4] using RoBERTa "
        "fine-tuned on over 600,000 records, and 83.8%–96.1% per-metric accuracy reported by Shahid and Debar [3] using "
        "BERT on 45,926 NVD records. This gap is expected and informative: transformer models leverage large-scale "
        "contextual pre-training and massive corpora, whereas our WEKA pipeline trains in under one minute on standard "
        "CPU hardware without GPU acceleration and offers direct feature-level interpretability via Information Gain "
        "rankings. Consistent with Khazaei et al. [1] and Han et al. [2], our results confirm that vulnerability "
        "descriptions alone contain substantial lexical signal for triage, especially for separating Medium web "
        "weaknesses (e.g., XSS) from High/Critical memory-corruption and code-execution flaws.",
    )

    add_todo_box(
        doc,
        "Haluk Baran Akbulut (Task 5 — Domain Error Analysis)",
        "Once full-dataset results are inserted in Section 5, add a concise paragraph here discussing the dominant "
        "domain-level error patterns (e.g., why certain High vs. Critical CVEs with similar remote-execution phrasing "
        "differ due to Privileges Required or User Interaction nuances not explicitly stated in short descriptions).",
    )

    add_subsection_heading(doc, "6.2 Limitations and Future Work")
    add_body_p(
        doc,
        "Several limitations were encountered during this study and suggest clear directions for future work:",
    )
    add_bullet_p(
        doc,
        "Severe Class Imbalance: ",
        "The Low severity class constitutes only ~1.75% of NVD CVEs, leading to low recall (0.086–0.143 for Random "
        "Forest and SMO) and suppressing Macro F1. Future work should systematically combine cost-sensitive learning, "
        "SMOTE/undersampling in reduced feature spaces, or threshold tuning to improve minority-class detection.",
    )
    add_bullet_p(
        doc,
        "Unigram Bag-of-Words Representation: ",
        "Standard unigram TF-IDF treats tokens independently and cannot distinguish multi-word security phrases "
        "(e.g., 'without authentication' vs. 'requires authentication' or 'remote code execution' vs. 'local denial "
        "of service'). Extending StringToWordVector with NGramTokenizer (unigrams + bigrams) or domain-specific "
        "security embeddings (e.g., SecBERT / RoBERTa) is a natural next step.",
    )
    add_bullet_p(
        doc,
        "Description-Only Information Ceiling: ",
        "Short or vague CVE descriptions sometimes omit key CVSS factors such as attack complexity, scope change, "
        "or affected software privileges. Incorporating structured metadata—such as CWE hierarchies, CPE vendor/product "
        "categories, and reference advisory tags—can help disambiguate borderline High/Critical cases.",
    )
    add_bullet_p(
        doc,
        "Temporal Evolution and CVSS v4.0: ",
        "Vulnerability terminology evolves alongside new software ecosystems, and the security community is beginning "
        "to adopt CVSS v4.0. Future extensions should evaluate longitudinal drift across newer CVE years (2024–2026) "
        "and adapt the pipeline to CVSS v4.0 severity labels.",
    )

    add_subsection_heading(doc, "6.3 Conclusion")
    add_body_p(
        doc,
        "This project demonstrated an end-to-end, leak-free text-mining and classification workflow in WEKA for "
        "predicting CVSS v3.1 severity levels from CVE descriptions. By combining disciplined NVD data cleaning, "
        "TF-IDF vectorization inside cross-validation folds, Information Gain feature selection, and multi-algorithm "
        "benchmarking, we showed that classical classifiers—led by Random Forest with Top-500/Top-1000 Information "
        "Gain features—deliver substantial improvements over the ZeroR baseline while remaining fast, reproducible, "
        "and interpretable for security triage workflows.",
    )

    # =========================================================================
    # REFERENCES (IEEE Style)
    # =========================================================================
    add_section_heading(doc, "References")

    references = [
        '[1] A. Khazaei, M. Ghasemzadeh, and V. Derhami, "An automatic method for CVSS score prediction using '
        'vulnerabilities description," J. Intell. Fuzzy Syst., vol. 30, no. 1, pp. 89–96, 2016, '
        "doi: 10.3233/IFS-151733.",
        '[2] Z. Han, X. Li, Z. Xing, H. Liu, and Z. Feng, "Learning to predict severity of software vulnerability '
        'using only vulnerability description," in Proc. IEEE Int. Conf. Software Maintenance and Evolution (ICSME), '
        "Shanghai, China, 2017, pp. 125–136, doi: 10.1109/ICSME.2017.52.",
        '[3] M. R. Shahid and H. Debar, "CVSS-BERT: Explainable natural language processing to determine the severity '
        'of a computer security vulnerability from its description," in Proc. 20th IEEE Int. Conf. Machine Learning '
        "and Applications (ICMLA), 2021, pp. 1600–1607, doi: 10.1109/ICMLA52953.2021.00256.",
        '[4] C. Bonhomme and A. Dulaunoy, "VLAI: A RoBERTa-based model for automated vulnerability severity '
        'classification," arXiv preprint arXiv:2507.03607, 2025.',
        '[5] National Institute of Standards and Technology (NIST), "National Vulnerability Database (NVD) Data Feeds '
        'and API," 2026. [Online]. Available: https://nvd.nist.gov/vuln/data-feeds',
        '[6] Forum of Incident Response and Security Teams (FIRST), "Common Vulnerability Scoring System v3.1: '
        'Specification Document," 2019. [Online]. Available: https://www.first.org/cvss/v3.1/specification-document',
        '[7] E. Frank, M. A. Hall, and I. H. Witten, "The WEKA Workbench," Online Appendix for Data Mining: Practical '
        "Machine Learning Tools and Techniques, 4th ed., Morgan Kaufmann, 2016.",
    ]

    for ref in references:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.left_indent = Cm(0.75)
        p.paragraph_format.first_line_indent = Cm(-0.75)
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(4)
        r = p.add_run(ref)
        format_run(r, size=12.0)

    doc.save(OUTPUT_DOCX)
    print(f"Successfully generated: {OUTPUT_DOCX.resolve()}")


if __name__ == "__main__":
    build_report()
