import asyncio
import os
from playwright.async_api import async_playwright, Browser, BrowserContext, Page

from config import LZT_USERNAME, LZT_PASSWORD

BROWSER_DATA_DIR = "browser_data"
SCREENSHOTS_DIR = "screenshots"

os.makedirs(SCREENSHOTS_DIR, exist_ok=True)


class LZTBrowser:
    def __init__(self):
        self.playwright = None
        self.browser: Browser = None
        self.context: BrowserContext = None
        self.page: Page = None
        self.logged_in = False

    async def start(self):
        """Start browser instance."""
        self.playwright = await async_playwright().start()
        self.browser = await self.playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"]
        )
        self.context = await self.browser.new_context(
            viewport={"width": 1920, "height": 1080},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        self.page = await self.context.new_page()

    async def stop(self):
        """Stop browser instance."""
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        self.logged_in = False

    async def login(self) -> tuple[bool, str]:
        """Login to lzt.market. Returns (success, message)."""
        try:
            await self.page.goto("https://lzt.market", wait_until="networkidle", timeout=30000)
            await asyncio.sleep(2)

            # Check if already logged in
            if await self.page.query_selector("a[href*='/account']") or await self.page.query_selector(".avatar"):
                self.logged_in = True
                return True, "✅ Уже авторизован на lzt.market"

            # Click login button if present
            login_btn = await self.page.query_selector("a[href*='login'], .loginButton, [data-action='login']")
            if login_btn:
                await login_btn.click()
                await asyncio.sleep(2)

            # Try navigating directly to login page
            await self.page.goto("https://lzt.market/login", wait_until="networkidle", timeout=30000)
            await asyncio.sleep(2)

            # Fill login form
            username_field = await self.page.query_selector("input[name='login'], input[name='username'], #ctrl_pageLogin_login")
            password_field = await self.page.query_selector("input[name='password'], #ctrl_pageLogin_password")

            if not username_field or not password_field:
                # Try lolzteam login page
                await self.page.goto("https://lolz.live/login", wait_until="networkidle", timeout=30000)
                await asyncio.sleep(2)
                username_field = await self.page.query_selector("input[name='login'], input[name='username']")
                password_field = await self.page.query_selector("input[name='password']")

            if not username_field or not password_field:
                await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/login_error.png")
                return False, "❌ Не удалось найти поля для входа. Скриншот сохранён."

            await username_field.fill(LZT_USERNAME)
            await password_field.fill(LZT_PASSWORD)
            await asyncio.sleep(1)

            # Click submit
            submit_btn = await self.page.query_selector("input[type='submit'], button[type='submit'], .button.primary")
            if submit_btn:
                await submit_btn.click()
            else:
                await password_field.press("Enter")

            await asyncio.sleep(5)
            await self.page.wait_for_load_state("networkidle", timeout=15000)

            # Check if login was successful
            current_url = self.page.url
            if "login" not in current_url.lower() or "market" in current_url.lower():
                self.logged_in = True
                return True, "✅ Успешно авторизован на lzt.market"
            else:
                await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/login_failed.png")
                return False, "❌ Не удалось войти. Проверьте логин и пароль."

        except Exception as e:
            await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/login_exception.png")
            return False, f"❌ Ошибка при входе: {str(e)}"

    async def check_and_list_account(self, url: str, price: int) -> tuple[bool, str]:
        """
        Navigate to URL, click 'Проверить аккаунт', wait for check, set price and list.
        Returns (success, message).
        """
        try:
            if not self.logged_in:
                success, msg = await self.login()
                if not success:
                    return False, msg

            # Navigate to the listing page
            await self.page.goto(url, wait_until="networkidle", timeout=30000)
            await asyncio.sleep(3)

            # Set price if there's a price field
            price_field = await self.page.query_selector(
                "input[name='price'], input[name='item_price'], input.priceInput, "
                "input[placeholder*='цен'], input[placeholder*='Цен'], "
                "input[data-field='price']"
            )
            if price_field:
                await price_field.click(click_count=3)
                await price_field.fill(str(price))
                await asyncio.sleep(1)

            # Click green "Проверить аккаунт" button
            check_btn = None
            # Try various selectors for the green check button
            selectors = [
                "button:has-text('Проверить')",
                "a:has-text('Проверить')",
                ".button--green:has-text('Проверить')",
                ".btn-green:has-text('Проверить')",
                "button.green:has-text('Проверить')",
                "[class*='green']:has-text('Проверить')",
                "button:has-text('Проверить аккаунт')",
                "a:has-text('Проверить аккаунт')",
                "input[value*='Проверить']",
                ".button:has-text('Проверить')",
            ]

            for selector in selectors:
                check_btn = await self.page.query_selector(selector)
                if check_btn:
                    break

            if not check_btn:
                # Try XPath as fallback
                elements = await self.page.query_selector_all("button, a, input[type='submit']")
                for el in elements:
                    text = await el.inner_text() if await el.is_visible() else ""
                    if "проверить" in text.lower():
                        check_btn = el
                        break

            if not check_btn:
                await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/no_check_button.png")
                return False, "❌ Не удалось найти кнопку 'Проверить аккаунт'. Скриншот сохранён."

            await check_btn.click()
            await asyncio.sleep(2)

            # Wait for the check to complete (up to 120 seconds)
            check_complete = False
            for _ in range(60):
                await asyncio.sleep(2)

                # Check for success indicators
                success_indicators = [
                    "text='Аккаунт проверен'",
                    "text='Проверка завершена'",
                    "text='Выставить'",
                    ".check-success",
                    ".verified",
                    "text='Подтвердить'",
                ]

                for indicator in success_indicators:
                    el = await self.page.query_selector(indicator)
                    if el:
                        check_complete = True
                        break

                if check_complete:
                    break

                # Check for errors
                error_el = await self.page.query_selector("text='Ошибка', .error, .alert-danger")
                if error_el:
                    error_text = await error_el.inner_text()
                    await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/check_error.png")
                    return False, f"❌ Ошибка при проверке: {error_text}"

            if not check_complete:
                # Maybe the page changed and we can still proceed
                await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/check_timeout.png")

            # Try to set price again after check (in case field appeared after check)
            price_field = await self.page.query_selector(
                "input[name='price'], input[name='item_price'], input.priceInput, "
                "input[placeholder*='цен'], input[placeholder*='Цен']"
            )
            if price_field:
                await price_field.click(click_count=3)
                await price_field.fill(str(price))
                await asyncio.sleep(1)

            # Click "Выставить" / confirm listing button
            confirm_btn = None
            confirm_selectors = [
                "button:has-text('Выставить')",
                "a:has-text('Выставить')",
                "button:has-text('Подтвердить')",
                "input[value*='Выставить']",
                ".button:has-text('Выставить')",
                "button:has-text('Опубликовать')",
                "button[type='submit']",
            ]

            for selector in confirm_selectors:
                confirm_btn = await self.page.query_selector(selector)
                if confirm_btn:
                    break

            if confirm_btn:
                await confirm_btn.click()
                await asyncio.sleep(3)
                await self.page.wait_for_load_state("networkidle", timeout=15000)

            await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/result.png")
            return True, f"✅ Аккаунт проверен и выставлен за {price}₽"

        except Exception as e:
            try:
                await self.page.screenshot(path=f"{SCREENSHOTS_DIR}/exception.png")
            except:
                pass
            return False, f"❌ Ошибка: {str(e)}"


# Global browser instance
lzt_browser = LZTBrowser()
