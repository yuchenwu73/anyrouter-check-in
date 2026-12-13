from datetime import datetime
from unittest.mock import AsyncMock, Mock

import pytest

import checkin
from utils.config import AccountConfig, AppConfig


@pytest.fixture
def run_checkin(tmp_path, monkeypatch):
	monkeypatch.chdir(tmp_path)
	monkeypatch.delenv('PROVIDERS', raising=False)
	monkeypatch.setattr(checkin, 'CHECKIN_START_HOUR', 8)
	monkeypatch.setattr(checkin.notify, 'push_message', Mock())
	clock = Mock()
	monkeypatch.setattr(checkin, 'datetime', clock)

	async def run(event, hour, provider, reward=0.0):
		clock.now.return_value = datetime(2026, 12, 14, hour, 10)
		monkeypatch.setenv('GITHUB_EVENT_NAME', event)
		account = AccountConfig(name='test', provider=provider, cookies=None)
		monkeypatch.setattr(checkin, 'load_accounts_config', lambda: [account])
		before = {'success': True, 'quota': 100.0, 'used_quota': 10.0}
		after = {**before, 'quota': 100.0 + reward, 'checkin_reward': reward}
		request = AsyncMock(return_value=(True, before, after))
		monkeypatch.setattr(checkin, 'check_in_account', request)
		with pytest.raises(SystemExit) as exit_info:
			await checkin.main()
		assert exit_info.value.code == 0
		return request.await_count

	return run


@pytest.mark.parametrize('provider', ['anyrouter', 'agentrouter'])
async def test_early_schedule_still_waits(run_checkin, provider, capsys):
	assert await run_checkin('schedule', 1, provider) == 0
	assert '本次检查 0 个账号，跳过 1 个，新增到账 0 个' in capsys.readouterr().out


@pytest.mark.parametrize('reward', [0.0, 25.0])
async def test_early_dispatch_checks_panel_once_then_rechecks_after_reset(run_checkin, reward):
	# 凌晨面板可能显示已签，也可能还有奖励可领。两种情况都不能挡住早上的新一轮。
	assert await run_checkin('workflow_dispatch', 1, 'anyrouter', reward) == 1
	assert await run_checkin('workflow_dispatch', 7, 'anyrouter') == 0
	assert await run_checkin('schedule', 8, 'anyrouter') == 1
	assert await run_checkin('workflow_dispatch', 9, 'anyrouter') == 0
	assert await run_checkin('schedule', 20, 'anyrouter') == 0


async def test_early_dispatch_honors_agentrouter_credit_for_rest_of_day(run_checkin):
	state: checkin.DailyState = {'date': '2026-12-14', 'accounts': {'test': {'max_total': 110.0}}}
	checkin.save_daily_state(state)
	assert await run_checkin('workflow_dispatch', 1, 'agentrouter', 5.0) == 1
	assert await run_checkin('workflow_dispatch', 2, 'agentrouter') == 0
	assert await run_checkin('schedule', 8, 'agentrouter') == 0


def test_dispatch_respects_custom_cookie_provider_reset(monkeypatch):
	monkeypatch.delenv('PROVIDERS', raising=False)
	provider = AppConfig.load_from_env().providers['agentrouter']
	provider.checkin_reset_hour = 6
	assert checkin.skip_reason_today({}, provider, 5, manual=True) is not None
	assert checkin.skip_reason_today({}, provider, 6, manual=True) is None
