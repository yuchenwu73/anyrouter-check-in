# AnyRouter + AgentRouter 多账号自动签到

[![GitHub Actions](https://github.com/millylee/anyrouter-check-in/workflows/PR%20Quality%20Checks/badge.svg)](https://github.com/millylee/anyrouter-check-in/actions)
[![codecov](https://codecov.io/gh/millylee/anyrouter-check-in/branch/main/graph/badge.svg)](https://codecov.io/gh/millylee/anyrouter-check-in)
[![pre-commit.ci status](https://results.pre-commit.ci/badge/github/millylee/anyrouter-check-in/main.svg)](https://results.pre-commit.ci/latest/github/millylee/anyrouter-check-in/main)
[![Python Version](https://img.shields.io/badge/python-3.11%2B-blue)](https://www.python.org/downloads/)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)
[![License](https://img.shields.io/github/license/millylee/anyrouter-check-in)](LICENSE)

## 本 Fork 的改动

Fork 自 [millylee/anyrouter-check-in](https://github.com/millylee/anyrouter-check-in)。

**AnyRouter 新版签到（2026-11-30）**。脚本用邮箱密码登录新版面板，或使用面板访问令牌。每次先查服务端今天的签到状态，未签到才提交 `POST /api/user/checkin`，按接口返回的额度发通知。旧 Cookie 账号需要改用上述一种登录方式。账号配置见 [配置说明](config/README.md)。

- **时间显示为北京时间** — workflow 里加了 `TZ: Asia/Shanghai`。上游用的是 runner 默认的 UTC，日志和通知里的时间会差 8 小时
- **通知只在有意义时发** — 上游的规则是「余额一变就通知」，而账号在使用中余额一直在动，一天能收到 4 封。改成只在**签到真正拿到额度**或**有账号签到失败**时推送，正常一天一封
- **签到结果判定更可靠** — 上游只看单次运行的余额差，而额度入账可能滞后于签到请求，立刻复读会拿到旧值、把已到账误判成「无变化」。改动三处：签到后轮询复读余额（`CHECKIN_SETTLE_ATTEMPTS` / `CHECKIN_SETTLE_DELAY_S` 可调）；用 `checkin_state.json` 记住每个账号**今天**有没有真的到账，跨运行、跨天自动重置；通知按到账时机分开措辞（详见下条），而不是含糊的「今日已签到，无变化」。签到接口的响应体也会打进日志，便于确认平台对「今天已签过」到底返回什么
- **通知措辞区分到账时机** — 额度可能由签到接口当场发放，也可能在浏览器登录动作时就已发放（邮箱密码账号即如此，读「签到前」余额时钱已进账，前后差值为 0）。两种都写成 `签到获得: +$25.00`（后者附「（08:57:24 观测到），登录时已到账」），一眼能看出本次运行挣到了钱；只有真正是今天早先运行拿到的才写「今日额度已到账 …，本次运行未再到账」
- **每个账号绑定一个固定出口节点** — agentrouter 对同一 IP 的连续请求会限流（返回 WAF 页而非 JSON），多账号时排在后面的会稳定失败。配置了 mihomo 代理时，每个走代理的账号会拿到**自己专属的一个出口节点**（通过 Clash API，`CHECKIN_PROXY_CONTROLLER`）：各地区轮流填队列、账号按名字排序入座，所以前几个账号自然落在不同国家，且**任何两个账号都不会共用一个 IP**。workflow 支持四个 Actions Secret 合并节点池，代理脚本本身支持任意数量的逐行订阅，并给节点加订阅前缀以避免重名。注意不是「每次换一个节点」——同一个账号的出口 IP 天天变动，本身就是平台判定账号异常的特征，所以优先回到固定节点；但会先用该账号的目标站实测链路，超时或断连才顺延，而且**先在同一个国家里换，整个国家都不通才跨国**。在 `accounts.json` 里调整账号顺序不会让任何账号换国家。地区池限定在港台新日韩（欧美/南美节点实测会 `Page.goto timeout`），订阅里流量/到期提示、客服信息、高倍率节点和「家宽」「星链」这类住宅线路都排除在外。主节点只从前两条订阅里挑（`CHECKIN_PROXY_PREFERRED_SUBS`，默认 `1,2`），其余订阅只在全都不通时兜底。读取失败时仍冷却 20 秒重试（`CHECKIN_AUTO_RETRY_ATTEMPTS` / `CHECKIN_AUTO_RETRY_DELAY_S` 可调）
- **WAF 403 自动换 IP 重登** — 阿里云 WAF 会按「账号 + 出口 IP」标记，被盯上后即使全新登录也过不去（实测清 profile 重登仍 403）。邮箱密码账号遇到 403 时会清掉缓存 profile、顺延到同地区的下一个出口节点、改走代理重新登录并重试一次；平时仍走直连，不影响其它账号。已知长期被拉黑的账号可以在配置里加 `"use_proxy": true`，一开始就走代理，不用每次先撞一次 403
- **账号密钥改名** — 本 fork 的 workflow 从 Secret `CHECKIN_ACCOUNTS` 读账号列表（因为里面不只有 AnyRouter，还有 AgentRouter 账号）。下文上游文档里写的 `ANYROUTER_ACCOUNTS` 在本 fork 不生效，配置格式不变
- **账号配置模板** — 新增 `config/` 目录，`./config/build.sh` 一条命令完成格式校验、压成单行、复制到剪贴板，不用手工压缩 JSON，漏个逗号也能当场发现（见 [config/README.md](config/README.md)）
- **运行超时兜底** — 实测遇到过 `apt-get update` 挂死，把 job 拖满 GitHub 默认的 6 小时上限，这次签到什么都没做也不会发通知。现在 job 限时 40 分钟、装系统依赖限时 8 分钟且 apt 失败自动重试一次，卡住会快速失败而不是白烧一次运行
- **到账后当天不再登录** — 两个平台都把「自动化刷量」写进了封禁条款，而签到额度一天只发一次：钱到手之后再跑，既拿不到东西，又多留一条自动化痕迹。所以确认到账的账号当天直接跳过，一个请求都不发；额度还没刷新时（`checkin_reset_hour`，anyrouter 早 8 点、agentrouter 零点）也不白跑；**只要尚未到账，后续调度就继续尝试，不再设每日失败次数上限**。另外两个平台刷新额度的时间不一样（agentrouter 零点、anyrouter 早 8 点），各自一到点就签的话，一天会分两批到账、收两封通知；所以统一等到 `CHECKIN_START_HOUR`（默认 `8`）之后才动手，所有账号在同一次运行里签完，只发一封汇总邮件，代价是 agentrouter 的额度晚几小时到手（当天领到就不作废），设成 `0` 可恢复「各平台一到刷新点就签」。这样成功账号每天大约只登录一次，失败账号会在后续调度继续重试。跳过的账号照样出现在通知里，标注余额是当日记录值
- **定时任务避开整点，顺带防撞车** — GitHub 的 `schedule` 在高负载时会延迟、甚至**直接丢弃**（实测 2026-08-27 早 8 点那次就没触发，官方文档也建议排在整点之外）。上游的 `0 */6 * * *` 四次全踩在整点上，其中北京时间凌晨 2 点那次还必然空跑——那时候两个平台的额度都没刷新。改成 `25 0,2,4,12 * * *`（北京 8:25 / 10:25 / 12:25 / 20:25）：全部排在额度刷新之后，上午留三次机会，被丢掉一两次也还能当天领到，晚上那次兜底。另外加了 `concurrency` 组，手动触发和定时任务撞上时排队而不是并发跑——否则同一个账号会被登录两次，多留一条自动化痕迹，两边的状态文件还会互相覆盖
- **session cookie 到期前预警** — cookie 账号的 session 大约 30 天失效，而上游是等它 401 才报错，那时当天的签到已经漏掉了。NewAPI 的 session cookie 只签名、不加密，签发时间戳可以直接读出来（格式 `base64("<unix 秒>|<载荷>|<签名>")`），据此估算剩余寿命：剩 5 天内就在通知开头提醒（`CHECKIN_COOKIE_WARN_DAYS`），必要时单独发一封。邮箱密码账号每次登录都换发新 cookie，不参与检查
- **外部触发方案（文档）** — 上一条只是把定时点挪开，治不了根：GitHub 的 `schedule` 在高负载时会**整次丢弃**，这是官方明说的设计，配置怎么改都躲不掉（实测一次 Actions 故障期间 4 个调度点丢了 3 个）。彻底的办法是让外部定时服务调 `workflow_dispatch` 的 REST API，**等于替你按下 Actions 页面上的 "Run workflow" 按钮**——不进调度队列，请求一到就立刻创建运行，没有丢弃这回事。新增 [docs/external-trigger.md](docs/external-trigger.md)，写了免费方案 cron-job.org 的逐字段配置、细粒度令牌怎么开（只给一个仓库的 `Actions: Read and write`，泄露了也只能让签到多跑几次）、返回码对照表和命令行验证方法。账号密码仍然只存在 GitHub Secret 里，不经过第三方。GitHub 自带的 `schedule` 建议保留当第二层兜底，两条路径由 `concurrency` 保证不会撞车

如果这几处改动对你有用，**欢迎 Star 或 Fork**。

> **关于 AgentRouter 的每日额度**：实测 agentrouter 前端没有任何签到接口（全站没有 sign_in / checkin / claim 一类的路径），$25 是**一次全新登录**的副产品——登录接口返回 `checked_in: true` 时才发放。用已有 session cookie 请求 `/api/user/self` 并不会触发（上游文档里「查询用户信息时自动签到」的说法不准确）。
>
> OAuth（Linux DO / GitHub）注册的账号原本只能手动退出重登来领，但**绑定邮箱并设置密码后就能走浏览器登录**，和邮箱密码账号一样自动到账：`GET /api/verification?email=…` 发验证码 → `GET /api/oauth/email/bind?email=…&code=…` 绑定 → `GET /api/reset_password?email=…` 走忘记密码流程拿到密码。这比把 Linux DO / GitHub 的会话 cookie 存进 Secret 安全得多——那等于把上游账号本身的钥匙交出去。注意 `checked_in: true` 只表示「今天签到过了」，当天第二次登录同样返回 true，所以不能拿它判断本次有没有进账，仍要看总额（余额 + 累计消耗）是否上升。

---

## 以下为上游原版说明

多平台多账号自动签到，理论上支持所有 NewAPI、OneAPI 平台，目前内置支持 Any Router 与 Agent Router，其它可根据文档进行摸索配置。

推荐搭配使用[Auo](https://github.com/millylee/auo)，支持任意 Claude Code Token 切换的工具。

**维护开源不易，如果本项目帮助到了你，请帮忙点个 Star，谢谢!**

用于 Claude Code 中转站 Any Router 网站多账号每日签到，一次 $25，限时注册即送 100 美金，[点击这里注册](https://anyrouter.top/register?aff=gSsN)。业界良心，支持 Claude Sonnet 4.5、GPT-5-Codex、Claude Code 百万上下文（使用 `/model sonnet[1m]` 开启），`gemini-2.5-pro` 模型。

## 功能特性

- ✅ 多平台（兼容 NewAPI 与 OneAPI）
- ✅ 单个/多账号自动签到
- ✅ 多种机器人通知（可选）
- ✅ 绕过 WAF 限制

## 使用方法

### 1. Fork 本仓库

点击右上角的 "Fork" 按钮，将本仓库 fork 到你的账户。

### 2. 获取账号信息

AnyRouter 支持邮箱密码或面板访问令牌。没有密码的 OAuth 账号可在登录后从「安全与访问」创建令牌。AgentRouter 使用邮箱密码完成登录。配置字段和面板令牌权限见 [账号配置说明](config/README.md)。

### 3. 设置 GitHub Environment Secret

1. 在你 fork 的仓库中，点击 "Settings" 选项卡
2. 在左侧菜单中找到 "Environments" -> "New environment"
3. 新建一个名为 `production` 的环境
4. 点击新建的 `production` 环境进入环境配置页
5. 点击 "Add environment secret" 创建 secret：
   - Name: `CHECKIN_ACCOUNTS`
   - Value: 你的多账号配置数据

### 4. 多账号配置格式

支持单个与多个账号配置，可选 `name` 和 `provider` 字段：

```json
[
  {
    "name": "我的主账号",
    "email": "account1@example.com",
    "password": "account1_password"
  },
  {
    "name": "备用账号",
    "provider": "agentrouter",
    "email": "account2@example.com",
    "password": "account2_password"
  }
]
```

**字段说明**：

- `email` + `password`：通过浏览器登录网站
- `access_token`：AnyRouter 控制台「安全与访问」中创建的面板访问令牌。填写后优先使用令牌
- `cookies`：旧版自定义平台的 session cookies
- `api_user`：session cookies 登录时用于请求头的 new-api-user 参数；邮箱密码登录可省略
- `provider` (可选)：指定使用的服务商，默认为 `anyrouter`
- `name` (可选)：自定义账号显示名称，用于通知和日志中标识账号
- `use_proxy` (可选)：覆盖该 provider 的代理设置。`true` 强制这个账号走代理（适合被 WAF 按「账号 + 出口 IP」拉黑的号），`false` 强制直连；不填则跟随 provider 的默认值

**默认值说明**：

- 如果未提供 `provider` 字段，默认使用 `anyrouter`（向后兼容）
- 如果未提供 `name` 字段，会使用 `Account 1`、`Account 2` 等默认名称
- `anyrouter` 与 `agentrouter` 配置已内置，无需填写

对于仍支持 session cookie 的自定义平台，可以按以下方式获取 `cookies` 和 `api_user`。

通过 F12 工具，切到 Application 面板，拿到 session 的值，最好重新登录下，该值 1 个月有效期，但有可能提前失效，失效后报 401 错误，到时请再重新获取。

![获取 cookies](./assets/request-session.png)

通过 F12 工具，切到 Network 面板，可以过滤下，只要 Fetch/XHR，找到带 `New-Api-User`，这个值正常是 5 位数，如果是负数或者个位数，正常是未登录。

![获取 api_user](./assets/request-api-user.png)

### 5. 启用 GitHub Actions

1. 在你的仓库中，点击 "Actions" 选项卡
2. 如果提示启用 Actions，请点击启用
3. 找到 "AnyRouter + AgentRouter 自动签到" workflow
4. 点击 "Enable workflow"

### 6. 测试运行

你可以手动触发一次签到来测试：

1. 在 "Actions" 选项卡中，点击 "AnyRouter + AgentRouter 自动签到"
2. 点击 "Run workflow" 按钮
3. 确认运行

![运行结果](./assets/check-in.png)

## 执行时间

- 脚本每 6 小时执行一次（1. action 无法准确触发，基本延时 1~1.5h；2. 目前观测到 anyrouter 的签到是每 24h 而不是零点就可签到）
- 你也可以随时手动触发签到

> 本 fork 补充：上面第 1 点其实还要更糟——GitHub 高负载时会把整次定时运行**直接丢弃**，当天就漏签了。想彻底解决见 [docs/external-trigger.md](docs/external-trigger.md)，用免费的外部定时服务替你按 "Run workflow"。

## 注意事项

- 各账号的凭据填写方式见 [账号配置说明](config/README.md)
- 可以在 Actions 页面查看详细的运行日志
- 支持部分账号失败，只要有账号成功签到，整个任务就不会失败
- AnyRouter 读取余额报 401 时，检查面板访问令牌是否仍有效。旧版自定义平台遇到 401 时，检查 session cookie
- 请求 200，但出现 Error 1040（08004）：Too many connections，官方数据库问题，目前已修复，但遇到几次了，详见 [#7](https://github.com/millylee/anyrouter-check-in/issues/7)

## 配置示例

### 基础配置

假设你有两个账号需要签到，不指定 provider 时默认使用 anyrouter：

```json
[
  {
    "email": "account1@example.com",
    "password": "account1_password"
  },
  {
    "access_token": "nap_请替换为面板访问令牌"
  }
]
```

### 多服务商配置

如果你需要同时使用多个服务商（如 anyrouter 和 agentrouter）：

```json
[
  {
    "name": "AnyRouter 主账号",
    "provider": "anyrouter",
    "email": "account1@example.com",
    "password": "account1_password"
  },
  {
    "name": "AgentRouter 备用",
    "provider": "agentrouter",
    "email": "account2@example.com",
    "password": "account2_password"
  }
]
```

## 自定义 Provider 配置（可选）

默认情况下，`anyrouter`、`agentrouter` 已内置配置，无需额外设置。如果你需要使用其他服务商，可以通过环境变量 `PROVIDERS` 配置：

### 基础配置（仅域名）

大多数情况下，只需提供 `domain` 即可，其他路径会自动使用默认值：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com"
  }
}
```

### 完整配置（自定义路径）

如果服务商使用了不同的 API 路径、请求头或需要 WAF 绕过，可以额外指定：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com",
    "login_path": "/auth/login",
    "sign_in_path": "/api/checkin",
    "user_info_path": "/api/profile",
    "api_user_key": "New-Api-User",
    "bypass_method": "waf_cookies",
    "waf_cookie_names": ["acw_tc", "cdn_sec_tc", "acw_sc__v2"]
  }
}
```

**关于 `bypass_method`**：

- 不设置或设置为 `null`：直接使用用户提供的 cookies 进行请求（适合无 WAF 保护的网站）
- 设置为 `"waf_cookies"`：使用 CloakBrowser 打开浏览器获取 WAF cookies 后再进行请求（适合有 WAF 保护的网站）

> 注：`anyrouter` 和 `agentrouter` 已内置默认配置，无需在 `PROVIDERS` 中配置

### 在 GitHub Actions 中配置

1. 进入你的仓库 Settings -> Environments -> production
2. 添加新的 secret：
   - Name: `PROVIDERS`
   - Value: 你的 provider 配置（JSON 格式）

**字段说明**：

- `domain` (必需)：服务商的域名
- `login_path` (可选)：浏览器访问的登录页面路径，自定义平台默认为 `/login`
- `sign_in_path` (可选)：签到 API 路径，默认为 `/api/user/sign_in`
- `auth_mode` (可选)：默认为 `cookie`。新版面板可配置 `bearer`，用临时浏览器和面板令牌读取余额，并在同一个签到路径上先 GET 再 POST
- `user_info_path` (可选)：用户信息 API 路径，默认为 `/api/user/self`
- `api_user_key` (可选)：API 用户标识请求头名称，默认为 `new-api-user`
- `bypass_method` (可选)：WAF 绕过方法
  - `"waf_cookies"`：使用 CloakBrowser 打开浏览器获取 WAF cookies 后再执行签到
  - 不设置或 `null`：直接使用用户 cookies 执行签到（适合无 WAF 保护的网站）
- `waf_cookie_names` (可选)：绕过 WAF 所需 cookie 的名称列表，`bypass_method` 为 `waf_cookies` 时必须设置
- `checkin_reset_hour` (可选)：平台每天几点刷新签到额度，默认 `0`。到点之前脚本不会为该平台的账号发任何请求——反正拿不到额度，白跑一趟只会多留一条自动化痕迹。内置 `anyrouter` 为 `8`，`agentrouter` 为 `0`

**配置示例**（完整）：

```json
{
  "customrouter": {
    "domain": "https://custom.example.com",
    "login_path": "/auth/login",
    "sign_in_path": "/api/checkin",
    "user_info_path": "/api/profile",
    "api_user_key": "x-user-id",
    "bypass_method": "waf_cookies"
  }
}
```

**内置配置说明**：

- `anyrouter`：
  - `auth_mode: "bearer"`
  - `login_path: "/sign-in"`
  - `sign_in_path: "/api/user/checkin"`（如在 `PROVIDERS` 中显式配置过旧路径，请删除旧路径或更新）
  - `checkin_reset_hour: 8`（早 8 点才刷新额度；实际起签时间取它和 `CHECKIN_START_HOUR` 里更晚的那个）
- `agentrouter`：
  - `bypass_method: "waf_cookies"`（需要获取 `acw_tc`）
  - `sign_in_path: null`（平台没有签到接口，额度靠「一次全新登录」发放）
  - `use_proxy: true`
  - `checkin_reset_hour: 0`（零点刷新）

**重要提示**：

- `PROVIDERS` 是可选的，不配置则使用内置的 `anyrouter` 和 `agentrouter`
- 自定义的 provider 配置会覆盖同名的默认配置

## 代理配置（可选）

内置的 `agentrouter` 默认 `use_proxy: true`。如果你的运行环境访问该平台不稳定，可以在 GitHub Actions 中配置 mihomo 订阅代理。

在仓库 Settings -> Secrets and variables -> Actions -> Repository secrets 中添加：

- `PROXY_SUBSCRIPTION_URL`：第一条 Clash/Mihomo 订阅链接。
- `PROXY_SUBSCRIPTION_URL_FALLBACK`：可选的第二条订阅链接；节点会与第一条合并，并自动加订阅前缀避免重名。
- `PROXY_SUBSCRIPTION_URL_3`：可选的第三条订阅链接。
- `PROXY_SUBSCRIPTION_URL_4`：可选的第四条订阅链接。

设置后，workflow 会运行 `scripts/setup_mihomo_proxy.sh`，启动本地代理并写入 `CHECKIN_PROXY_URL`、`CHECKIN_PROXY_CONTROLLER`。

`CHECKIN_PROXY_CONTROLLER` 指向 mihomo 的 Clash API（默认 `http://127.0.0.1:9091`，端口可用 `PROXY_CONTROLLER_PORT` 改）。设置后，每个走代理的账号会绑定订阅里的**一个固定出口节点**——各地区轮流填队列、账号按名字排序入座，所以账号之间互不共用 IP，而单个账号每天又落在同一个节点上（IP 稳定比 IP 分散更重要，同一个号频繁换出口本身就可疑）。选中节点后会直接探测该账号的平台域名；目标站超时或断连时先在同地区顺延，整个地区都不通才跨地区，全部探测失败则回退到自动选优（`AUTO` 组）。主节点只从 `CHECKIN_PROXY_PREFERRED_SUBS` 指定的订阅里挑（默认 `1,2`，即 `PROXY_SUBSCRIPTION_URL` 和 `PROXY_SUBSCRIPTION_URL_FALLBACK`），其余订阅的节点只在前面全都不通时兜底；节点名里带「家宽」「星链」的住宅线路一律不用。不设置则所有账号共用同一出口。

参与分配的节点会过滤流量、到期、客服等机场说明项，以及「5倍消耗」这种高倍率节点（会成倍烧套餐流量）。主节点只从低延迟地区里挑（港、台、新、日、韩），其余地区仅在这些全都不通时作兜底——实测欧美和南美节点虽然能通过连通性探测，但慢到浏览器登录 30 秒超时。

本地可以把订阅逐行写入仓库根目录的 `.proxy-subscriptions`。该文件已加入 `.gitignore`，应保持 `600` 权限；代理脚本在未传环境变量时会自动读取它。

本地运行时也可以直接使用已有代理：

```bash
CHECKIN_PROXY_URL=http://127.0.0.1:7890
PROVIDERS={"agentrouter":{"use_proxy":true}}
```

如果使用订阅脚本，默认会用 `https://www.google.com/generate_204` 测试代理连通性；也可以通过 `PROXY_TEST_URL` 覆盖。

## 开启通知

脚本支持多种通知方式，可以通过配置以下环境变量开启，如果 `webhook` 有要求安全设置，例如钉钉，可以在新建机器人时选择自定义关键词，填写 `AnyRouter`。

### 邮箱通知(STMP)

- `EMAIL_USER`: 发件人邮箱地址/STMP 登录地址
- `EMAIL_PASS`: 发件人邮箱密码/授权码
- `EMAIL_SENDER`: 邮件显示的发件人地址(可选，默认: EMAIL_USER)
- `CUSTOM_SMTP_SERVER`: 自定义发件人 SMTP 服务器(可选)
- `EMAIL_TO`: 收件人邮箱地址

### 钉钉机器人

- `DINGDING_WEBHOOK`: 钉钉机器人的 Webhook 地址

### 飞书机器人

- `FEISHU_WEBHOOK`: 飞书机器人的 Webhook 地址

### 企业微信机器人

- `WEIXIN_WEBHOOK`: 企业微信机器人的 Webhook 地址

### PushPlus 推送

- `PUSHPLUS_TOKEN`: PushPlus 的 Token

### Server 酱

- `SERVERPUSHKEY`: Server 酱的 SendKey

### Telegram Bot

- `TELEGRAM_BOT_TOKEN`: Telegram Bot 的 Token
- `TELEGRAM_CHAT_ID`: Telegram Chat ID

### Gotify 推送

- `GOTIFY_URL`: Gotify 服务的 URL 地址（例如: https://your-gotify-server/message）
- `GOTIFY_TOKEN`: Gotify 应用的访问令牌
- `GOTIFY_PRIORITY`: Gotify 消息优先级 (1-10, 默认为 9)

### Bark 推送

- `BARK_KEY`: Bark 应用的 Key（APP 打开时即可看到）
- `BARK_SERVER`: 自建 Bark 服务器地址 (可选，默认: https://api.day.app)

配置步骤：

1. 在仓库的 Settings -> Environments -> production -> Environment secrets 中添加上述环境变量
2. 每个通知方式都是独立的，可以只配置你需要的推送方式
3. 如果某个通知方式配置不正确或未配置，脚本会自动跳过该通知方式

## 故障排除

如果签到失败，请检查：

1. 账号配置格式是否正确
2. cookies 是否过期
3. API User 是否正确
4. 网站是否更改了签到接口
5. 查看 Actions 运行日志获取详细错误信息

## 本地开发环境设置

如果你需要在本地测试或开发，请按照以下步骤设置：

```bash
# 安装所有依赖
uv sync --dev

# 安装 AnyRouter 使用的 Chromium 和 AgentRouter 使用的 CloakBrowser
uv run python -m playwright install --no-shell chromium
uv run python -m cloakbrowser install
# 如需使用本地浏览器，可设置 CLOAKBROWSER_BINARY_PATH=/path/to/browser

# 创建 .env 文件并配置（注意：JSON 必须是单行格式）
# 示例：
# ANYROUTER_ACCOUNTS=[{"name":"账号1","email":"your@email.com","password":"your_password"}]
# PROVIDERS={"agentrouter":{"domain":"https://agentrouter.org"}}
# PROXY_SUBSCRIPTION_URL=https://example.com/sub?token=xxx
# CHECKIN_PROXY_URL=http://127.0.0.1:7890

# 运行签到脚本
uv run checkin.py
```

## 测试

```bash
uv sync --dev

# 浏览器相关测试或本地登录可安装 CloakBrowser，或设置 CLOAKBROWSER_BINARY_PATH 指向本地浏览器
uv run python -m cloakbrowser install

# 运行测试
uv run pytest tests/

# 查看测试覆盖率
uv run pytest tests/ --cov=. --cov-report=html
```

## 贡献指南

欢迎贡献代码！在提交 Pull Request 之前，请阅读[贡献指南](CONTRIBUTING.md)。

### 代码质量

本项目使用以下工具确保代码质量：

- **Ruff**: 代码风格检查和格式化
- **MyPy**: 静态类型检查
- **Bandit**: 安全漏洞扫描
- **Pytest**: 自动化测试
- **pre-commit**: Git 提交前自动检查

所有 Pull Request 会自动运行以下检查：

- ✅ 代码风格检查（Ruff Lint & Format）
- ✅ 类型检查（MyPy）
- ✅ 安全扫描（Bandit）
- ✅ 测试运行（Pytest）
- ✅ 测试覆盖率报告（Codecov）

### 本地开发

```bash
# 安装开发依赖
uv sync --dev

# 安装 pre-commit 钩子
uv run pre-commit install

# 运行代码检查
uv run ruff check .
uv run ruff format .
uv run mypy .
uv run bandit -r . -c pyproject.toml

# 运行测试
uv run pytest tests/ --cov=.
```

## 免责声明

本脚本仅用于学习和研究目的，使用前请确保遵守相关网站的使用条款.
