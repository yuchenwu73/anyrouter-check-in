import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from playwright.async_api import Browser, BrowserContext

import checkin
from utils.browser import launch_login_context, load_browser_login_settings
from utils.config import ProviderConfig


def test_browser_login_settings_records_profile_persistence(monkeypatch, tmp_path):
	monkeypatch.setenv('CHECKIN_BROWSER_PROFILE_DIR', str(tmp_path))

	settings = load_browser_login_settings('Account 1', 'agentrouter', persist_profile=False)

	assert settings.persist_profile is False
	assert settings.profile_dir == tmp_path / 'agentrouter' / 'Account 1'


@pytest.mark.asyncio
async def test_launch_login_context_uses_persistent_context_when_enabled(monkeypatch, tmp_path):
	calls = {}
	context = AsyncMock(spec=BrowserContext)

	async def fake_launch_persistent_context_async(profile_dir, **kwargs):
		calls['profile_dir'] = profile_dir
		calls['kwargs'] = kwargs
		return context

	monkeypatch.setitem(
		sys.modules,
		'cloakbrowser',
		SimpleNamespace(launch_persistent_context_async=fake_launch_persistent_context_async),
	)

	settings = load_browser_login_settings('Account 1', 'anyrouter', persist_profile=True)
	settings = settings.__class__(
		headless=settings.headless,
		humanize=False,
		wait_timeout_ms=settings.wait_timeout_ms,
		profile_dir=tmp_path / 'profiles' / 'anyrouter' / 'Account 1',
		cloakbrowser_binary_path=settings.cloakbrowser_binary_path,
		persist_profile=settings.persist_profile,
	)

	result = await launch_login_context(settings)

	assert result is context
	assert calls['profile_dir'] == str(settings.profile_dir)


@pytest.mark.asyncio
async def test_launch_login_context_closes_browser_for_ephemeral_context(monkeypatch, tmp_path):
	class FakeContext:
		def __init__(self):
			self.closed = False

		async def close(self):
			self.closed = True

	class FakeBrowser:
		def __init__(self):
			self.context = FakeContext()
			self.closed = False
			self.context_kwargs = {}
			self.launch_kwargs = {}

		async def new_context(self, **kwargs):
			self.context_kwargs = kwargs
			return self.context

		async def close(self):
			self.closed = True

	browser = FakeBrowser()

	async def fake_launch_async(**kwargs):
		browser.launch_kwargs = kwargs
		return browser

	monkeypatch.setitem(
		sys.modules,
		'cloakbrowser',
		SimpleNamespace(launch_async=fake_launch_async),
	)

	settings = load_browser_login_settings('Account 1', 'agentrouter', persist_profile=False)
	settings = settings.__class__(
		headless=settings.headless,
		humanize=False,
		wait_timeout_ms=settings.wait_timeout_ms,
		profile_dir=tmp_path / 'profiles' / 'agentrouter' / 'Account 1',
		cloakbrowser_binary_path=settings.cloakbrowser_binary_path,
		persist_profile=settings.persist_profile,
	)

	context = await launch_login_context(settings)
	await context.close()

	assert browser.context.closed is True
	assert browser.closed is True
	assert not settings.profile_dir.exists()


async def test_ephemeral_browser_closes_even_when_context_close_fails(monkeypatch):
	browser = AsyncMock(spec=Browser)
	browser.new_context.return_value.close.side_effect = RuntimeError('context close failed')
	monkeypatch.setattr('cloakbrowser.launch_async', AsyncMock(return_value=browser))
	settings = load_browser_login_settings('test', 'agentrouter', persist_profile=False)
	context = await launch_login_context(settings)

	with pytest.raises(RuntimeError, match='context close failed'):
		await context.close()
	browser.close.assert_awaited_once_with()


async def test_login_keeps_only_complete_cookies_and_uses_last_value(monkeypatch):
	context = AsyncMock(spec=BrowserContext)
	context.cookies.return_value = [
		{'name': 'session', 'value': 'old'},
		{'name': 'empty', 'value': ''},
		{'name': '', 'value': 'unnamed'},
		{'name': 'missing'},
		{'value': 'missing'},
		{'name': 'session', 'value': 'current'},
	]
	monkeypatch.setattr(checkin, 'launch_login_context', AsyncMock(return_value=context))
	monkeypatch.setattr(checkin, 'prepare_browser_page', AsyncMock())
	monkeypatch.setattr(checkin, 'navigate_login_page', AsyncMock())
	monkeypatch.setattr(checkin, 'is_logged_in', AsyncMock(return_value=True))
	monkeypatch.setattr(checkin, 'verify_browser_login', AsyncMock(return_value={'id': 42}))
	provider = ProviderConfig(name='test', domain='https://example.invalid')

	result = await checkin.login_with_credentials('test', provider, 'test', 'test@example.invalid', 'unused')

	assert result is not None
	assert result.cookies == {'session': 'current'}
	assert result.api_user == '42'
	context.close.assert_awaited_once_with()
