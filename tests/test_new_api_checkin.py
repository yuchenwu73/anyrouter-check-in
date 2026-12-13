import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, Mock
from urllib.parse import urlsplit

import pytest
from playwright.async_api import Page

import checkin
from utils.config import AccountConfig, AppConfig, load_accounts_config

TOKEN = 'test-panel-token'
USER_INFO = ('GET', '/api/user/self')
CHECKIN_STATUS = ('GET', '/api/user/checkin')
CHECKIN = ('POST', '/api/user/checkin')


def response(data):
	return {'status': 200, 'payload': {'success': True, 'data': data}}


def balance(quota=50_000_000, used=10_000_000):
	return response({'quota': quota, 'used_quota': used})


def status(checked):
	return response({'stats': {'checked_in_today': checked}})


def requests_made(page):
	requests = [call.args[1] for call in page.evaluate.await_args_list]
	assert all(request['token'] == TOKEN for request in requests)
	return [(request['method'], urlsplit(request['url']).path) for request in requests]


@pytest.fixture
def panel(monkeypatch):
	monkeypatch.delenv('PROVIDERS', raising=False)
	monkeypatch.setattr(checkin, 'CHECK_IN_SETTLE_ATTEMPTS', 1)
	monkeypatch.setattr(checkin, 'CHECK_IN_SETTLE_DELAY_S', 0)
	app = AppConfig.load_from_env()
	app.providers['anyrouter'].domain = 'https://panel.example.invalid'
	page = AsyncMock(spec=Page)

	@asynccontextmanager
	async def session(account, *args, **kwargs):
		yield page, account.access_token

	open_session = Mock(side_effect=session)
	monkeypatch.setattr(checkin, 'open_panel_session', open_session)
	return app, page, open_session


@pytest.fixture
def account():
	return AccountConfig(cookies=None, access_token=TOKEN)


async def test_checked_in_account_reads_state_without_posting(panel, account):
	app, page, _ = panel
	page.evaluate.side_effect = [balance(), status(True)]

	success, before, after = await checkin.check_in_account(account, 0, app)

	assert success
	assert before is not None and before['quota'] == after['quota'] == 100.0
	assert after['checkin_reward'] == 0.0
	assert requests_made(page) == [USER_INFO, CHECKIN_STATUS]


async def test_new_checkin_uses_the_award_from_the_server(panel, account):
	app, page, _ = panel
	page.evaluate.side_effect = [
		balance(),
		status(False),
		response({'quota_awarded': 12_500_000, 'checkin_date': '2026-11-30'}),
		balance(quota=61_500_000, used=11_000_000),
	]

	success, before, after = await checkin.check_in_account(account, 0, app)

	assert success
	assert before is not None and before['quota'] == 100.0
	assert after['quota'] == 123.0
	assert after['used_quota'] == 22.0
	assert after['checkin_reward'] == 25.0
	assert requests_made(page) == [USER_INFO, CHECKIN_STATUS, CHECKIN, USER_INFO]


@pytest.mark.parametrize(
	('replies', 'expected_requests', 'error'),
	[
		([{'status': 401, 'payload': None}], [USER_INFO], 'HTTP 401'),
		([balance(), {'status': 401, 'payload': None}], [USER_INFO, CHECKIN_STATUS], 'HTTP 401'),
		([balance(), status('false')], [USER_INFO, CHECKIN_STATUS], '签到状态格式异常'),
	],
)
async def test_failed_read_never_posts_checkin(panel, account, replies, expected_requests, error):
	app, page, _ = panel
	page.evaluate.side_effect = replies

	success, _, after = await checkin.check_in_account(account, 0, app)

	assert not success
	assert error in after['error']
	assert requests_made(page) == expected_requests


async def test_legacy_cookie_reports_migration_without_opening_browser(panel):
	app, page, open_session = panel
	account = AccountConfig(cookies={'session': 'old-cookie'}, api_user='123')

	success, before, after = await checkin.check_in_account(account, 0, app)

	assert not success
	assert before is None
	assert 'access_token' in after['error']
	assert '旧 session Cookie' in after['error']
	open_session.assert_not_called()
	page.evaluate.assert_not_awaited()


async def test_confirmed_checkin_keeps_the_award_if_balance_read_fails(panel, account):
	app, page, _ = panel
	page.evaluate.side_effect = [
		balance(),
		status(False),
		response({'quota_awarded': 12_500_000}),
		{'status': 503, 'payload': None},
	]

	success, before, after = await checkin.check_in_account(account, 0, app)

	assert success
	assert before is not None and before['quota'] == 100.0
	assert not after['success']
	assert after['checkin_reward'] == 25.0
	assert 'HTTP 503' in after['error']
	assert requests_made(page) == [USER_INFO, CHECKIN_STATUS, CHECKIN, USER_INFO]


async def test_duplicate_checkin_refreshes_status_and_balance_without_reposting(panel, account):
	app, page, _ = panel
	page.evaluate.side_effect = [
		balance(),
		status(False),
		{'status': 200, 'payload': {'success': False, 'message': 'You have already checked in today'}},
		status(True),
		balance(quota=62_500_000),
	]

	success, before, after = await checkin.check_in_account(account, 0, app)

	assert success
	assert before is not None and before['quota'] == 100.0
	assert after['quota'] == 125.0 and after['checkin_reward'] == 0.0
	assert requests_made(page) == [USER_INFO, CHECKIN_STATUS, CHECKIN, CHECKIN_STATUS, USER_INFO]


def test_skip_panel_account_requires_confirmed_status_and_todays_balance(panel):
	app, _, _ = panel
	provider = app.providers['anyrouter']

	assert checkin.skip_reason_today({'reward': 25.0}, provider, 23) is None
	assert checkin.skip_reason_today({'checked_in': True}, provider, 23) is None
	record: checkin.AccountRecord = {'checked_in': True}
	checkin.remember_balance(record, 125, 20)
	assert checkin.skip_reason_today(record, provider, 23) == '今日已签到'


def test_load_account_with_only_a_panel_token(monkeypatch):
	monkeypatch.setenv('ANYROUTER_ACCOUNTS', json.dumps([{'name': 'Panel account', 'access_token': f' {TOKEN} '}]))

	accounts = load_accounts_config()

	assert accounts is not None and len(accounts) == 1
	assert accounts[0].access_token == TOKEN
	assert TOKEN not in repr(accounts[0])
