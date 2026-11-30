# 账号配置模板

用来生成 GitHub Secret `CHECKIN_ACCOUNTS` 的值。

## 用法

```bash
cp config/accounts.example.json config/accounts.json
vim config/accounts.json        # 填入自己的账号
./config/build.sh               # 校验 + 压成单行 + 复制到剪贴板
```

然后把输出粘贴到仓库 Settings → Secrets and variables → Actions → `CHECKIN_ACCOUNTS`。

`build.sh` 会先校验 JSON 语法和字段完整性，格式错了会直接指出问题，避免推上去才发现配置是坏的。

> `config/accounts.json` 和 `config/oneline.txt` 含密码，已在 `.gitignore` 中忽略，不会被提交。

## 登录方式

**邮箱密码**适用于 AnyRouter 和 AgentRouter。脚本打开网站的登录页面提交凭据。

```json
{
  "name": "备注名",
  "provider": "anyrouter",
  "email": "your@email.com",
  "password": "your_password"
}
```

**AnyRouter 面板访问令牌**适用于使用 GitHub 或 Linux DO 登录的账号，也可用于开启登录二次验证的账号。登录 AnyRouter 后，从「安全与访问 → 会话与访问 → 访问令牌」创建令牌，勾选 `profile:read`、`wallet:read`、`wallet:write`。将生成的 `nap_` 开头令牌填入 `access_token` 并保存进 `CHECKIN_ACCOUNTS`。模型调用的 `sk-` 密钥用于模型 API。

```json
{
  "name": "备注名",
  "provider": "anyrouter",
  "access_token": "nap_请替换为面板访问令牌"
}
```

已有 AnyRouter `cookies` 和 `api_user` 配置的账号需要改用邮箱密码或面板访问令牌。签到本身弹出安全验证时，请在网页完成当天签到。

## 字段说明

| 字段 | 必需 | 说明 |
|---|---|---|
| `email` + `password` | 选一种 | 浏览器自动登录 |
| `access_token` | 选一种 | AnyRouter 面板访问令牌 |
| `cookies` + `api_user` | 选一种 | 旧版自定义平台的 session 登录 |
| `provider` | 否 | `anyrouter`（默认）或 `agentrouter` |
| `name` | 否 | 备注名，用于日志和通知，不填则显示 `Account 1` |

同一数组可包含多种登录方式。对 AnyRouter 账号，同时填写面板访问令牌和邮箱密码时，优先使用令牌。
