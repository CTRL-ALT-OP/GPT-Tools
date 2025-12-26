import time
from typing import Dict, List

from bs4 import BeautifulSoup
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

from .driver import create_chrome_driver


def _extract_results(page_source: str, is_scholar: bool) -> List[Dict[str, str]]:
    soup = BeautifulSoup(page_source, "html.parser")
    results: List[Dict[str, str]] = []

    # Detect common block pages (e.g., Google CAPTCHA / unusual traffic).
    lowered = page_source.lower()
    if "unusual traffic" in lowered and "google" in lowered:
        return [
            {
                "url": "",
                "title": "Google blocked automated traffic",
                "snippet": "CAPTCHA page encountered. Automated results are unavailable.",
            }
        ]

    if is_scholar:
        for entry in soup.select("div.gs_r.gs_or.gs_scl"):
            title_el = entry.select_one("h3.gs_rt a") or entry.select_one("h3.gs_rt")
            url = title_el.get("href") if title_el else None
            title = title_el.get_text(strip=True) if title_el else None
            snippet_el = entry.select_one("div.gs_rs")
            snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
            if url and title:
                results.append({"url": url, "title": title, "snippet": snippet})
    else:
        # Modern Google layout: anchors with class zReHs contain the title; snippets are nearby VwiC3b blocks.
        anchors = soup.select("a.zReHs")
        if not anchors:
            anchors = soup.select("a h3")
        for a_tag in anchors:
            h3 = a_tag.select_one("h3")
            url = a_tag.get("href")
            title = h3.get_text(strip=True) if h3 else None
            snippet_el = a_tag.find_next("div", class_="VwiC3b")
            snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
            if url and title:
                results.append({"url": url, "title": title, "snippet": snippet})

    return results


def _run_search(query: str, base_url: str, result_selector: str) -> List[Dict[str, str]]:
    driver = create_chrome_driver()
    try:
        driver.get(base_url.format(query=query))
        # Allow the page to settle without failing hard on slow elements.
        try:
            WebDriverWait(driver, 8).until(
                EC.presence_of_element_located((By.CSS_SELECTOR, result_selector))
            )
        except Exception:
            # Continue with whatever content is available.
            pass
        time.sleep(1.5)  # allow lazy-loaded snippets to render
        return _extract_results(driver.page_source, "scholar.google" in base_url)
    finally:
        driver.quit()


def perform_google_search(query: str) -> List[Dict[str, str]]:
    """Run a Google web search and return parsed results."""
    url = "https://www.google.com/search?q={query}&hl=en"
    try:
        return _run_search(query, url, "div.g")
    except Exception as exc:  # noqa: BLE001
        return [
            {
                "url": "",
                "title": "Google search failed",
                "snippet": f"Error: {exc}",
            }
        ]


def perform_scholar_search(query: str) -> List[Dict[str, str]]:
    """Run a Google Scholar search and return parsed results."""
    url = "https://scholar.google.com/scholar?q={query}&hl=en"
    try:
        return _run_search(query, url, "div.gs_r")
    except Exception as exc:  # noqa: BLE001
        return [
            {
                "url": "",
                "title": "Google Scholar search failed",
                "snippet": f"Error: {exc}",
            }
        ]

