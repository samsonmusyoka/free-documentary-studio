import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from ...config import settings
from ...policy import FreeOnlyViolation
from .plan import (
    DocumentaryPlan,
    build_stepfun_prompt,
    normalize_plan_for_duration,
    parse_documentary_plan,
)


def _edge_path() -> str | None:
    candidates = [
        Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"),
    ]
    return next((str(path) for path in candidates if path.is_file()), None)


def _launch_options(headless: bool) -> dict:
    options = {
        "user_data_dir": str(settings.stepfun_profile_dir),
        "headless": headless,
        "accept_downloads": True,
    }
    executable = settings.stepfun_browser_command or _edge_path()
    if executable:
        options["executable_path"] = executable
    return options


def studio_profile_ready() -> bool:
    return settings.stepfun_profile_dir.exists() and any(settings.stepfun_profile_dir.iterdir())


def login_to_stepfun_studio() -> None:
    settings.stepfun_profile_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(**_launch_options(headless=False))
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(settings.stepfun_studio_url, wait_until="domcontentloaded", timeout=60_000)
        print("Sign in to StepFun Studio in the opened browser.")
        input("After sign-in completes, press Enter here to save the local session...")
        context.close()


def generate_documentary_plan(topic: str, target_minutes: int, language: str) -> DocumentaryPlan:
    if not studio_profile_ready():
        raise RuntimeError(
            "StepFun Studio is not signed in. Run: .venv\\Scripts\\python.exe -m app stepfun-login"
        )
    prompt = build_stepfun_prompt(topic, target_minutes, language)
    settings.stepfun_profile_dir.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(
            **_launch_options(headless=settings.stepfun_headless)
        )
        page = context.pages[0] if context.pages else context.new_page()
        page.goto(settings.stepfun_studio_url, wait_until="domcontentloaded", timeout=60_000)
        page.wait_for_timeout(2_000)
        if page.get_by_role("button", name="Sign in").count():
            context.close()
            raise RuntimeError(
                "StepFun Studio session expired. Run: .venv\\Scripts\\python.exe -m app stepfun-login"
            )
        composer = page.locator('textarea[placeholder*="Start with a task"]').first
        composer.wait_for(state="visible", timeout=30_000)
        composer.fill(prompt)
        send = page.locator('button[aria-label="Send"]').first
        send.click()

        deadline = time.monotonic() + 1_200
        last_text = ""
        stable_since = time.monotonic()
        while time.monotonic() < deadline:
            page.wait_for_timeout(2_000)
            body_text = page.locator("body").inner_text()
            response_text = body_text.replace(prompt, "").strip()
            if response_text == body_text.strip():
                normalized_body = " ".join(body_text.split())
                normalized_prompt = " ".join(prompt.split())
                if normalized_prompt in normalized_body:
                    response_text = normalized_body.replace(normalized_prompt, "").strip()
            lowered = response_text.lower()
            if any(
                message in lowered
                for message in ("quota exceeded", "usage limit reached", "no free generations", "upgrade to continue")
            ):
                context.close()
                raise FreeOnlyViolation(
                    "StepFun free quota is exhausted. Stop and notify the operator; no paid fallback or quota bypass is allowed."
                )
            try:
                plan = parse_documentary_plan(response_text)
                context.close()
                return normalize_plan_for_duration(plan, target_minutes * 60)
            except ValueError:
                pass
            if response_text != last_text:
                last_text = response_text
                stable_since = time.monotonic()
            elif time.monotonic() - stable_since > 60 and '"scenes"' in response_text:
                context.close()
                raise ValueError("StepFun Studio returned incomplete or invalid JSON")
        context.close()
        raise TimeoutError("StepFun Studio did not finish the documentary plan within 20 minutes")
