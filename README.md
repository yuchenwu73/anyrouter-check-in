# AnyRouter + AgentRouter 多账号自动签到

[![自动签到](https://github.com/yuchenwu73/anyrouter-check-in/actions/workflows/checkin.yml/badge.svg)](https://github.com/yuchenwu73/anyrouter-check-in/actions/workflows/checkin.yml)
[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![License](https://img.shields.io/github/license/yuchenwu73/anyrouter-check-in)](LICENSE)

通过 GitHub Actions 为多个 AnyRouter 和 AgentRouter 账号自动签到，支持手动检查和到账通知。基于 [millylee/anyrouter-check-in](https://github.com/millylee/anyrouter-check-in) 独立维护。

[首次配置](#首次配置) · [手动签到](#手动签到) · [查看结果](#查看结果) · [通知设置](#通知设置) · [故障排除](#故障排除) · [本地运行](#本地运行)

## 手动签到

**凌晨也可以直接运行，无需修改定时配置。** 在自己的仓库打开 **Actions → AnyRouter + AgentRouter 自动签到 → Run workflow**，选择 `main`，保留默认选项并确认。要用最新代码，请新建一次运行。

| 运行时间（北京时间） | AnyRouter | AgentRouter |
| --- | --- | --- |
| 00:00 至 07:59 手动运行 | 先读面板状态，服务端确认未签才提交。已确认且有当天余额记录的账号会跳过 | 从零点起可检查，当天已记录到账的账号会跳过 |
| 08:00 起再次运行 | 凌晨确认过的账号会再查一次。若面板仍显示已签，不会重复提交 | 继续沿用当天的到账记录，未到账的账号可以重试 |

例如，01:10 手动领到了 AnyRouter 奖励，08:25 的定时任务仍会查询面板。**08:00 是默认的复查分界点**，脚本会在此后的首次运行中复查。能否再领由平台决定，脚本无法指定历史日期补签。

两个可选开关默认关闭。勾选「只发一封测试通知」会跳过签到，用已有缓存生成测试消息。开启调试模式会输出详细日志，并上传可用的调试截图，保留 14 天。公开仓库中的日志和截图可能暴露账号信息，请谨慎开启。

## 执行时间

| 触发方式 | 北京时间 | 行为 |
| --- | --- | --- |
| [GitHub 定时任务](.github/workflows/checkin.yml) | 08:25、10:25、12:25、20:25 | 每天安排四次，按平台和统一起始时间检查 |
| **Run workflow** | 随时 | 任务启动后按手动规则检查 |
| [外部定时服务](docs/external-trigger.md)（可选） | 示例为 09:00、21:00 | 调用 `workflow_dispatch`，与手动运行共用规则 |

工作流使用 `Asia/Shanghai` 时区。定时表达式 `25 0,2,4,12 * * *` 按 UTC 计算。GitHub 在高负载时可能[延迟或跳过定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)。三种触发方式都需要仓库的 Actions 处于启用状态。

## 查看结果

打开对应的运行记录，进入 **checkin → 执行签到**，搜索 `[STATS] 本次检查`。以下是一次运行的统计示例。

```text
[STATS] 本次检查 8 个账号，跳过 0 个，新增到账 7 个，失败 0 个
```

这里的 8 个账号都做了检查，其中 7 个确认有新增奖励。另一个账号可能已在网页签过，具体看它的日志。**绿色对勾只表示工作流成功结束**，全部跳过或部分账号失败时也可能显示绿色。

| 日志 | 含义 |
| --- | --- |
| `[SKIP]` | 本次没有向该账号发请求。原因可能是已有确认记录，或定时任务尚未到起签时间 |
| `[SUCCESS] … 今日已签到` | 本次已向面板查询，服务端返回已签 |
| `[STATE] … credited today` | 本次记录了新增到账金额 |
| `[FAILED]` | 查看该账号的具体报错和后续重试结果，最终失败数以 `[STATS]` 为准 |

AnyRouter 先查询签到状态，只有明确返回未签到时才提交 `POST /api/user/checkin`。AgentRouter 使用邮箱密码重新登录，并对比「余额 + 累计消耗」的历史最高读数。首次没有基线时，会先建立记录。

工作流通过 Actions 缓存保存 `checkin_state.json`，以账号显示名区分记录。跨天后清除当日奖励和签到标记，保留余额基线。缓存丢失、重命名账号或换分支可能导致重新检查。[同一并发组](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)内一次只运行一个任务，连续点击可能替换排队中的任务。

## 首次配置

### 1. 准备仓库

将项目完整推送到自己的独立仓库，或点击 **Fork** 创建副本。确认默认分支包含 [`.github/workflows/checkin.yml`](.github/workflows/checkin.yml)。已有独立仓库的用户无需重新 Fork。

### 2. 配置账号

在 **Settings → Secrets and variables → Actions → New repository secret** 新建 `CHECKIN_ACCOUNTS`，值为非空 JSON 数组。也可以在 **Settings → Environments → production** 配置同名环境密钥。工作流使用 `production` 环境，[同名环境密钥优先](https://docs.github.com/en/actions/reference/security/secrets#naming-your-secrets)，选择一处维护即可。

```json
[
  {
    "name": "AnyRouter 主账号",
    "provider": "anyrouter",
    "access_token": "nap_请替换为面板访问令牌"
  },
  {
    "name": "AgentRouter 备用",
    "provider": "agentrouter",
    "email": "account@example.com",
    "password": "请替换为账号密码"
  }
]
```

- **AnyRouter** 支持邮箱密码或面板访问令牌。两者都填时优先使用 `access_token`。旧版 Session Cookie 需要更换。面板令牌权限见[账号配置说明](config/README.md)。
- **AgentRouter** 使用邮箱密码。通过第三方登录注册的账号，需要先在平台完成邮箱和密码设置。
- **账号名称**建议使用稳定、互不重复的别名。省略 `name` 会按位置生成 `Account 1` 等名称，调整顺序可能串用历史记录。省略 `provider` 默认使用 `anyrouter`。
- 使用 [JSON 模板](config/accounts.example.json) 和 [`config/build.sh`](config/build.sh) 可以在本地校验、压缩账号配置。不要把真实配置、密码、令牌或订阅地址提交到 Git。

### 3. 验证首次运行

在 **Actions** 中选择签到工作流。若显示 **Enable workflow**，先启用，再按[手动签到](#手动签到)运行一次。确认日志里的账号数量和平台符合预期。需要通知时，再配置下方的渠道并单独测试。

## 通知设置

将需要的变量按[账号密钥](#2-配置账号)的方式添加到 GitHub Secrets。本地运行时写入 `.env`。多个渠道可以同时使用。

| 渠道 | 必填 | 可选 |
| --- | --- | --- |
| 邮件（SMTP） | `EMAIL_USER`、`EMAIL_PASS`、`EMAIL_TO` | `EMAIL_SENDER`、`CUSTOM_SMTP_SERVER` |
| 钉钉 | `DINGDING_WEBHOOK` | 机器人如要求关键词，可用 `AnyRouter` |
| 飞书 | `FEISHU_WEBHOOK` | — |
| 企业微信 | `WEIXIN_WEBHOOK` | — |
| PushPlus | `PUSHPLUS_TOKEN` | — |
| Server 酱 | `SERVERPUSHKEY` | — |
| Telegram | `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID` | — |
| Gotify | `GOTIFY_URL`、`GOTIFY_TOKEN` | `GOTIFY_PRIORITY`（1 到 10，默认 9） |
| Bark | `BARK_KEY` | 自建服务填写 `BARK_SERVER` |

邮件使用 SMTP SSL 端口 465。`EMAIL_PASS` 按邮箱服务商要求填写密码或授权码。`EMAIL_SENDER` 默认使用 `EMAIL_USER`，SMTP 主机默认取 `smtp.<邮箱域名>`。

新增到账、账号失败、签到后余额暂时读不到或旧版 Cookie 快到期时，脚本会尝试通知。仅有消费扣款或所有账号都已签到时，通常不会推送。验证渠道可在 **Run workflow** 中勾选「只发一封测试通知」，再查看对应渠道的发送结果。

## 故障排除

| 现象 | 优先检查 |
| --- | --- |
| 到点没有新记录 | 先检查仓库 **Actions** 页面是否有停用提示、签到工作流是否已启用，再确认默认分支中存在工作流文件。可用 **Run workflow** 验证能否创建新任务 |
| 外部服务返回 `422` | 读取响应中的 `message`。若为 `Actions has been disabled for this repository`，先处理仓库级停用。其他情况检查分支和请求体，详见[外部触发排查](docs/external-trigger.md#验证与排错) |
| 运行成功但没到账 | 查看 `[STATS]` 和 `[SKIP]`。确认未勾选「只发一封测试通知」，再区分面板已签、未到起签时间和没有余额基线 |
| 凭据更新后仍报 401 | 检查 `production` 是否有覆盖仓库配置的同名密钥。AnyRouter 检查面板令牌有效期和权限，旧版自定义平台检查 Cookie |
| 平台要求安全验证 | 在平台网页完成验证或当天签到，再查看账号状态 |
| 运行中断且没有通知 | 签到任务最长运行 40 分钟。检查是否在安装浏览器、启动虚拟显示或执行签到时超时，脚本可能还没执行到通知步骤 |

公开仓库连续 60 天无活动时，GitHub 会[自动停用定时工作流](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows)。如果仓库或账户受 [GitHub 平台限制](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository)，普通开关可能无法恢复，需要联系 GitHub 支持。

## 自定义 Provider 配置（可选）

内置的 `anyrouter` 和 `agentrouter` 可直接使用。如需添加平台或覆盖内置配置，设置 `PROVIDERS`。每个条目都需要 `domain`。覆盖内置平台时，未填写的字段会继承该平台的默认值。

```json
{
  "customrouter": {
    "domain": "https://custom.example.com",
    "login_path": "/login",
    "sign_in_path": "/api/checkin",
    "user_info_path": "/api/user/self",
    "api_user_key": "New-Api-User",
    "checkin_reset_hour": 0
  }
}
```

| 字段 | 说明 |
| --- | --- |
| `auth_mode` | 自定义平台默认 `cookie`。AnyRouter 使用 `bearer`，登录路径为 `/sign-in`，签到路径为 `/api/user/checkin` |
| `login_path`、`user_info_path` | 默认分别是 `/login` 和 `/api/user/self` |
| `sign_in_path` | 自定义平台默认 `/api/user/sign_in`。AgentRouter 为 `null`，通过登录检查奖励 |
| `api_user_key` | 旧版平台请求头的键名，默认 `new-api-user` |
| `checkin_reset_hour` | 平台起签小时。AnyRouter 默认为 8，AgentRouter 和新建平台默认为 0 |
| `use_proxy` | 是否使用已配置的代理。账号上的同名布尔值优先 |
| `persist_profile` | 是否持久化旧版浏览器登录配置。两个内置平台默认关闭 |
| `bypass_method`、`waf_cookie_names` | 旧版平台可选的 Cookie 配置，默认关闭。详见 [ProviderConfig](utils/config.py) |

定时签到取 `checkin_reset_hour` 和 `CHECKIN_START_HOUR`（默认 8）中更晚的时间。手动运行跳过统一等待时间，`bearer` 面板可提前查状态，其他平台仍遵守各自的起签小时。

仅对支持 Session 的旧版自定义平台，可在账号中配置 `cookies` 和 `api_user`。参见 [Cookie 示例](assets/request-session.png) 和 [请求头示例](assets/request-api-user.png)。脚本按默认 30 天的有效期估算到期时间，提前 5 天提醒，可用 `CHECKIN_COOKIE_LIFETIME_DAYS` 和 `CHECKIN_COOKIE_WARN_DAYS` 调整。

## 代理配置（可选）

AgentRouter 默认启用 `use_proxy`，AnyRouter 默认关闭。GitHub Actions 可通过 `PROXY_SUBSCRIPTION_URL` 配置主订阅，通过 `PROXY_SUBSCRIPTION_URL_FALLBACK` 配置备用订阅。工作流每次启动时拉取订阅，结束时停止代理。没有可用代理地址时，脚本可能直连。

[代理脚本](scripts/setup_mihomo_proxy.sh)支持逐行读取本地 `.proxy-subscriptions`，建议限制文件权限为 `600`。本地已有代理时，可以直接在 `.env` 设置 `CHECKIN_PROXY_URL=http://127.0.0.1:7890`。使用控制器时，`CHECKIN_PROXY_CONTROLLER` 指向 Clash API，默认地址为 `http://127.0.0.1:9091`。节点选择受账号名、订阅顺序和可用性影响，无法保证出口 IP 始终固定或互不重复。

## 本地运行

依赖 Python 3.11 或更高版本和 [uv](https://docs.astral.sh/uv/)。首次使用时，按 [`.env.example`](.env.example) 创建本地 `.env`。把账号数组写到 `ANYROUTER_ACCOUNTS`，建议使用单行 JSON。GitHub 上对应的密钥名是 `CHECKIN_ACCOUNTS`。

```bash
uv sync --frozen --dev
uv run python -m playwright install --no-shell chromium
uv run python -m cloakbrowser install
```

以下命令会访问真实账号，任选一条执行。第一条遵循定时任务的时间限制，第二条模拟 **Run workflow**，可在凌晨提前检查。

```bash
TZ=Asia/Shanghai uv run checkin.py
TZ=Asia/Shanghai GITHUB_EVENT_NAME=workflow_dispatch uv run checkin.py
```

本地和 GitHub Actions 各自保存签到记录。请避免同时运行。需要调整签到后的余额复查次数和间隔时，可设置 `CHECKIN_SETTLE_ATTEMPTS` 和 `CHECKIN_SETTLE_DELAY_S`。

## 测试与贡献

在项目根目录运行以下检查。默认测试会跳过真实通知发送。

```bash
uv run pytest tests/ -q
uv run mypy .
uv run ruff check --no-fix .
uv run ruff format --check .
uv run bandit -r . -c pyproject.toml
```

提交代码前请阅读[贡献指南](CONTRIBUTING.md)。使用本项目时请遵守各平台的服务条款。
