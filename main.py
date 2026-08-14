import argparse
import os
import platform
import re
import subprocess
import time
from shutil import which

from dotenv import load_dotenv
from google import genai
from google.genai import types
from google.genai.errors import APIError

from docx_style import build_styled_docx
from pdf_export import export_docx_to_pdf
from prompts.system_instruction import SYSTEM_INSTRUCTION

load_dotenv()

client = genai.Client()

OUTPUT_DIR = "output"
DOCX_PATH = os.path.join(OUTPUT_DIR, "tailored_cv.docx")


def tailor_resume(base_cv: str, job_description: str) -> str:
    prompt = f"""
    Please tailor the following candidate's Base CV for the target Job Description according to your system instructions.

    # TARGET JOB DESCRIPTION:
    {job_description}

    # BASE CV:
    {base_cv}
    """

    print("CV Tracer: analyzing job description and tailoring CV...")

    max_retries = 3
    base_delay = 2

    for attempt in range(max_retries):
        try:
            response = client.models.generate_content(
                model="gemini-flash-latest",
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.2,
                ),
            )

            cleaned_text = re.sub(
                r"^```markdown\s*|^```\s*|```$",
                "",
                response.text.strip(),
                flags=re.MULTILINE,
            )
            return cleaned_text

        except APIError as e:
            if attempt < max_retries - 1:
                sleep_time = base_delay * (2**attempt)
                print(
                    f"API call failed ({e.message}). Retrying in {sleep_time}s... (Attempt {attempt + 1}/{max_retries})"
                )
                time.sleep(sleep_time)
            else:
                print("Max retries exceeded.")
                raise e


def clear_output_dir(output_dir: str = OUTPUT_DIR) -> None:
    """Keep output folder clean: remove previous generated files."""
    os.makedirs(output_dir, exist_ok=True)
    for name in os.listdir(output_dir):
        path = os.path.join(output_dir, name)
        if os.path.isfile(path):
            os.remove(path)


def export_tailored_cv(markdown_result: str, output_dir: str = OUTPUT_DIR) -> str:
    """Build DOCX from tailored markdown. Overwrites output/tailored_cv.docx."""
    clear_output_dir(output_dir)
    build_styled_docx(markdown_result, DOCX_PATH)
    open_in_libreoffice(DOCX_PATH)
    return DOCX_PATH


def process_and_export_cv(
    target_jd: str,
    base_cv_path: str = "data/base_cv.txt",
) -> str:
    """Read base CV, tailor against target JD, and export DOCX."""
    if not os.path.exists(base_cv_path):
        raise FileNotFoundError(f"Ensure '{base_cv_path}' exists.")

    with open(base_cv_path, "r", encoding="utf-8") as f:
        base_cv = f.read()

    markdown_result = tailor_resume(base_cv, target_jd)
    return export_tailored_cv(markdown_result)


def open_in_libreoffice(file_path: str) -> None:
    """Opens the specified DOCX file in LibreOffice cross-platform."""
    abs_path = os.path.abspath(file_path)
    system_name = platform.system()

    try:
        if system_name == "Darwin":
            soffice = "/Applications/LibreOffice.app/Contents/MacOS/soffice"
            if os.path.exists(soffice):
                subprocess.Popen([soffice, abs_path])
            else:
                subprocess.Popen(["open", "-a", "LibreOffice", abs_path])
        elif system_name == "Linux":
            subprocess.Popen([which("soffice") or which("libreoffice") or "libreoffice", abs_path])
        elif system_name == "Windows":
            subprocess.Popen(["soffice", abs_path], shell=True)
        else:
            raise RuntimeError(f"Unsupported platform: {system_name}")

        print(f"Opening '{abs_path}' in LibreOffice...")
    except Exception as e:
        print(f"Failed to open LibreOffice automatically: {e}")


def generate_from_files() -> str:
    base_cv_path = "data/base_cv.txt"
    target_jd_path = "data/target_jd.txt"

    if not os.path.exists(base_cv_path) or not os.path.exists(target_jd_path):
        raise FileNotFoundError(
            "Ensure 'base_cv.txt' and 'target_jd.txt' exist in the 'data/' directory."
        )

    with open(base_cv_path, "r", encoding="utf-8") as f:
        base_cv = f.read()

    with open(target_jd_path, "r", encoding="utf-8") as f:
        target_jd = f.read()

    markdown_result = tailor_resume(base_cv, target_jd)
    docx_path = export_tailored_cv(markdown_result)
    print(f"\nCV Tracer completed! Exported to '{docx_path}'.")
    return docx_path


def convert_to_pdf() -> str:
    pdf_path = export_docx_to_pdf()
    print(f"\nCV Tracer completed! Exported to '{pdf_path}'.")
    return pdf_path


def main() -> None:
    parser = argparse.ArgumentParser(description="CV Tracer")
    parser.add_argument(
        "command",
        nargs="?",
        default="generate",
        choices=["generate", "pdf"],
        help="generate: tailor CV from data/ files (default); pdf: convert output DOCX to PDF",
    )
    args = parser.parse_args()

    if args.command == "pdf":
        convert_to_pdf()
    else:
        generate_from_files()


if __name__ == "__main__":
    main()
