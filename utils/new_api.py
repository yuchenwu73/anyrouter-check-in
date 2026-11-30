"""Authenticate to the New API panel and make requests in the browser session."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from playwright.async_api import Error as BrowserError
from playwright.async_api import Page, Response, async_playwright
from playwright.async_api import TimeoutError as BrowserTimeoutError

from utils.browser import load_browser_login_settings
from utils.config import AccountConfig, ProviderConfig
from utils.proxy import get_proxy_server


class PanelApiError(Exception):
	def __init__(self, message: str, *, already_checked: bool = False):
		super().__init__(message)
		self.already_checked = already_checked


def _api_data(status: int, payload: object, operation: str) -> dict:
	if status != 200:
		raise PanelApiError(f'{operation}失败（HTTP {status}）')
	if not isinstance(payload, dict):
		raise PanelApiError(f'{operation}未返回 JSON，站点可能要求网页验证')
	if payload.get('success') is not True:
		message = str(payload.get('message', '')).lower()
		if any(word in message for word in ('turnstile', '安全验证', '人机验证')):
			raise PanelApiError(f'{operation}需要在网页上完成安全验证')
		already_checked = any(word in message for word in ('已经签到', '已签到', 'already checked in'))
		raise PanelApiError(f'{operation}被站点拒绝', already_checked=already_checked)
	data = payload.get('data')
	if not isinstance(data, dict):
		raise PanelApiError(f'{operation}返回的数据格式异常')
	return data


async def _login(page: Page, domain: str, email: str, password: str, timeout_ms: int) -> str:
	form = page.locator('form').filter(has=page.locator('input[name="password"]'))
	submit = form.locator('button[type="submit"]')
	login_endpoint = f'{domain}/api/user/login'

	def is_login_response(response: Response) -> bool:
		return response.request.method == 'POST' and response.url.partition('?')[0] == login_endpoint

	try:
		await form.locator('input[name="username"]').fill(email, timeout=timeout_ms)
		await form.locator('input[name="password"]').fill(password, timeout=timeout_ms)
		async with page.expect_response(is_login_response, timeout=timeout_ms) as pending:
			await submit.click(timeout=timeout_ms)
		response = await pending.value
	except BrowserTimeoutError as exc:
		raise PanelApiError('登录等待超时，请检查登录页面是否要求安全验证') from exc
	try:
		payload = await response.json()
	except (BrowserError, ValueError):
		payload = None

	data = _api_data(response.status, payload, '登录')
	if data.get('flow_token'):
		raise PanelApiError('登录需要在网页上完成二次验证，可为该账号配置面板访问令牌')
	access_token = data.get('access_token')
	if not isinstance(access_token, str) or not access_token:
		raise PanelApiError('登录响应缺少面板访问令牌')
	return access_token


@asynccontextmanager
async def open_panel_session(
	account: AccountConfig, account_name: str, provider: ProviderConfig, *, use_proxy: bool
) -> AsyncIterator[tuple[Page, str]]:
	settings = load_browser_login_settings(account_name, account.provider, persist_profile=False)
	domain = provider.domain.rstrip('/')
	origin = urlsplit(domain)
	proxy_url = get_proxy_server(use_proxy=use_proxy)
	access_token = account.access_token
	async with async_playwright() as playwright:
		browser = await playwright.chromium.launch(
			channel='chromium', headless=settings.headless, proxy={'server': proxy_url} if proxy_url else None
		)
		try:
			page = await browser.new_page()
			await page.goto(
				f'{domain}{provider.login_path}', wait_until='domcontentloaded', timeout=settings.wait_timeout_ms
			)
			await page.locator('#root').wait_for(state='attached', timeout=settings.wait_timeout_ms)
			current = urlsplit(page.url)
			if (current.scheme, current.netloc) != (origin.scheme, origin.netloc):
				raise PanelApiError('登录页面跳转到了其他站点')
			if not access_token:
				assert account.email is not None and account.password is not None
				access_token = await _login(page, domain, account.email, account.password, settings.wait_timeout_ms)
			yield page, access_token
		finally:
			await browser.close()


async def request_panel_data(page: Page, url: str, access_token: str, operation: str, *, method: str = 'GET') -> dict:
	try:
		reply = await page.evaluate(
			"""async ({url, token, method}) => {
				const response = await fetch(url, {
					method,
					mode: 'same-origin',
					credentials: 'same-origin',
					redirect: 'error',
					cache: 'no-store',
					headers: {Accept: 'application/json', Authorization: 'Bearer ' + token},
					signal: AbortSignal.timeout(30000),
				});
				return {status: response.status, payload: await response.json().catch(() => null)};
			}""",
			{'url': url, 'token': access_token, 'method': method},
		)
	except BrowserError as exc:
		raise PanelApiError(f'{operation}请求失败或超时') from exc
	return _api_data(reply['status'], reply['payload'], operation)
