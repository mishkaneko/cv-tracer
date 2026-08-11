import os
import shutil
import subprocess

DOCX_PATH = "output/tailored_cv.docx"
PDF_PATH = "output/tailored_cv.pdf"


def find_soffice() -> str | None:
    candidates = [
        shutil.which("soffice"),
        shutil.which("libreoffice"),
        "/Applications/LibreOffice.app/Contents/MacOS/soffice",
    ]
    for candidate in candidates:
        if candidate and os.path.isfile(candidate):
            return candidate
    return None


def export_docx_to_pdf(
    docx_path: str = DOCX_PATH,
    pdf_path: str = PDF_PATH,
) -> str:
    """Convert a DOCX file to PDF using LibreOffice."""
    if not os.path.exists(docx_path):
        raise FileNotFoundError(
            f"DOCX not found at '{docx_path}'. Run `python3 main.py` first."
        )

    soffice = find_soffice()
    if not soffice:
        raise RuntimeError(
            "LibreOffice not found. Install it with: brew install --cask libreoffice"
        )

    output_dir = os.path.dirname(pdf_path) or "."
    os.makedirs(output_dir, exist_ok=True)

    subprocess.run(
        [soffice, "--headless", "--convert-to", "pdf", "--outdir", output_dir, docx_path],
        check=True,
        capture_output=True,
        text=True,
    )

    generated_pdf = os.path.join(output_dir, f"{os.path.splitext(os.path.basename(docx_path))[0]}.pdf")
    if generated_pdf != pdf_path and os.path.exists(generated_pdf):
        os.replace(generated_pdf, pdf_path)

    if not os.path.exists(pdf_path):
        raise RuntimeError("PDF conversion finished but the output file was not created.")

    return pdf_path
