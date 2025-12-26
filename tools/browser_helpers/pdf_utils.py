import base64
import time
from pathlib import Path

from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .driver import create_chrome_driver

PDF_CACHE_DIR = Path("tmp_pdfs")


def _ensure_cache_dir() -> Path:
    PDF_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    return PDF_CACHE_DIR


def _safe_filename(url: str) -> str:
    # Make a filesystem-safe stem while preserving some URL info.
    clean = (
        url.replace("https://", "")
        .replace("http://", "")
        .replace("/", "_")
        .replace("?", "_")
        .replace("&", "_")
        .replace("=", "_")
    )
    ts = int(time.time())
    return f"{ts}_{clean[:120] or 'page'}.pdf"


def save_page_as_pdf(url: str) -> Path:
    """
    Render the given URL in Chrome and persist the PDF in tmp_pdfs/.

    Files are kept for inspection; callers should NOT delete them.
    """
    cache_dir = _ensure_cache_dir()
    driver = create_chrome_driver(headless=False)
    try:
        driver.get(url)
        WebDriverWait(driver, 15).until(EC.presence_of_element_located((By.TAG_NAME, "body")))
        pdf_data = driver.execute_cdp_cmd(
            "Page.printToPDF",
            {"printBackground": True, "paperWidth": 8.27, "paperHeight": 11.69},
        )
        pdf_bytes = base64.b64decode(pdf_data["data"])
        pdf_path = cache_dir / _safe_filename(url)
        pdf_path.write_bytes(pdf_bytes)
        return pdf_path
    finally:
        driver.quit()

