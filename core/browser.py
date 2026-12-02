"""Cross-platform Playwright Chromium launcher utilities."""

import os
import shutil
import sys

CANDIDATE_CHROME_PATHS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
)

CANDIDATE_CHROME_COMMANDS = (
    "google-chrome",
    "google-chrome-stable",
    "chromium",
    "chromium-browser",
)


def find_chrome_executable() -> str | None:
    """
    Return an available system Chrome/Chromium binary path, or None so Playwright
    falls back to its own bundled Chromium installation.
    """
    env_path = (os.getenv("CHROME_PATH") or "").strip()
    if env_path and os.path.exists(env_path):
        return env_path

    for path in CANDIDATE_CHROME_PATHS:
        if os.path.exists(path):
            return path

    for cmd in CANDIDATE_CHROME_COMMANDS:
        resolved = shutil.which(cmd)
        if resolved:
            return resolved

    return None


def chromium_launch_options(executable_path: str | None = None) -> dict:
    """Build cross-platform keyword arguments for playwright.chromium.launch()."""
    args = ["--disable-blink-features=AutomationControlled"]
    if sys.platform.startswith("linux"):
        args.extend(["--no-sandbox", "--disable-dev-shm-usage"])

    options: dict = {
        "headless": True,
        "args": args,
    }
    chosen_path = executable_path if executable_path is not None else find_chrome_executable()
    if chosen_path:
        options["executable_path"] = chosen_path
    return options
