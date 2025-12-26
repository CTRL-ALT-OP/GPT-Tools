import sys
from typing import Any

import undetected_chromedriver as uc
from random_user_agent.params import OperatingSystem, SoftwareName
from random_user_agent.user_agent import UserAgent
from selenium.common.exceptions import WebDriverException
from selenium.webdriver.chrome.options import Options as ChromeOptions
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager


def _build_options(user_agent: str, headless: bool) -> Any:
    options: Any = ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
        options.add_argument("--disable-gpu")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,800")
    options.add_argument(f"user-agent={user_agent}")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_argument("--disable-extensions")
    options.add_argument("--disable-popup-blocking")
    return options


def _random_user_agent() -> str:
    rotator = UserAgent(
        software_names=[SoftwareName.CHROME.value],
        operating_systems=[
            OperatingSystem.WINDOWS.value,
            OperatingSystem.MACOS.value,
            OperatingSystem.LINUX.value,
        ],
        limit=100,
    )
    return rotator.get_random_user_agent()


def _wrap_quit(driver):
    """Wrap driver.quit to silence late __del__ errors from undetected-chromedriver."""
    orig_quit = getattr(driver, "quit", None)

    def quiet_quit():
        if orig_quit is None:
            return
        try:
            orig_quit()
        except OSError:
            # Handles invalid handle errors that can surface during interpreter shutdown.
            pass
        except Exception:
            pass

    driver.quit = quiet_quit  # type: ignore[attr-defined]
    try:
        # Avoid undetected-chromedriver calling quit again during GC.
        driver.__del__ = lambda self=driver: None  # type: ignore[assignment]
    except Exception:
        pass
    return driver


def create_chrome_driver(headless: bool = False):
    """
    Create an undetected Chrome driver with UA rotation.

    Headless is disabled by default to reduce bot detection.
    """
    user_agent = _random_user_agent()

    service = Service(ChromeDriverManager().install())
    options = _build_options(user_agent, headless=headless)

    try:
        driver = uc.Chrome(service=service, options=options, headless=headless)
    except WebDriverException as exc:
        print("Failed to start undetected Chrome WebDriver.", file=sys.stderr)
        raise exc

    driver.set_page_load_timeout(20)
    return _wrap_quit(driver)

