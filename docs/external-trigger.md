# 用外部定时服务触发签到

如果 GitHub 的定时任务经常延迟，可以让 cron-job.org 在北京时间 09:00 和 21:00 额外发起两次检查。保留原来的四个定时点即可，无需修改 [checkin.yml](../.github/workflows/checkin.yml)。

外部服务向 GitHub 发送 `workflow_dispatch` 请求，效果和点击 **Run workflow** 相同。签到仍在 GitHub Actions 内执行，第三方只需要 GitHub 触发令牌，无需填写签到账号或密码。仓库 Actions 被停用时，两种定时方式都会受影响。

## 创建令牌

打开 GitHub 的[细粒度个人访问令牌页面](https://github.com/settings/personal-access-tokens/new)，为这个任务单独创建令牌。

| 设置 | 建议值 |
| --- | --- |
| Token name | `checkin-trigger` |
| Expiration | 设置有效期，并在到期前更新外部任务的请求头 |
| Repository access | **Only select repositories**，只选运行签到的仓库 |
| Repository permissions → Actions | **Read and write** |

**请把令牌当作密码保管。** Actions 写权限除了触发运行，还能[停用工作流](https://docs.github.com/en/rest/actions/workflows#disable-a-workflow)。只将令牌交给可信的调度服务。不要把它贴进仓库、截图或公开日志。泄露后立即撤销并更换。

## 配置 cron-job.org

在 [cron-job.org](https://cron-job.org/) 创建一个任务。把下方地址中的 `OWNER` 和 `REPO` 换成自己的仓库所有者和仓库名。保留 `checkin.yml` 文件名。

```text
https://api.github.com/repos/OWNER/REPO/actions/workflows/checkin.yml/dispatches
```

| 设置 | 值 |
| --- | --- |
| 激活任务 | 开启 |
| 时区 | `Asia/Shanghai` |
| 自定义计划 | `0 9,21 * * *`，一个任务每天发两次 |
| 调度到期 | 长期运行时留空 |
| 请求方法 | `POST` |
| 请求本体 | `{"ref":"main"}`，分支名有变化时同步修改 |
| HTTP 基本身份验证 | 关闭，使用下方的 Authorization 请求头 |
| 保存响应 | 建议开启，便于查看 GitHub 的错误消息 |
| 通知 | 建议开启首次失败、恢复和因连续失败被停用的提醒 |

添加以下四个请求头。把 `YOUR_TOKEN` 替换为刚生成的令牌，保留 `Bearer` 后的空格。

| 请求头 | 值 |
| --- | --- |
| `Accept` | `application/vnd.github+json` |
| `Authorization` | `Bearer YOUR_TOKEN` |
| `X-GitHub-Api-Version` | `2022-11-28` |
| `Content-Type` | `application/json` |

保存前核对下一次运行时间。如果计划安排在北京时间 08:00 前，程序会按[手动签到规则](../README.md#手动签到)提前检查。

## 验证与排错

**点击「测试运行」会真实触发签到。** 若只想验证消息渠道，请在 GitHub 的 **Run workflow** 页面勾选「只发一封测试通知」。

1. 在外部服务查看 HTTP 状态和响应本体。使用上述 API 版本和请求体时，成功通常返回 `204 No Content`。
2. 到仓库 **Actions** 查看新运行，确认分支为 `main` 或你指定的分支。GitHub 接受请求后，任务仍可能排队。
3. 等任务完成，打开 **checkin → 执行签到**，查看 [`[STATS]` 统计和账号日志](../README.md#查看结果)。HTTP 成功仅代表触发请求成功。

| 响应 | 处理方法 |
| --- | --- |
| `204` 或 `200` | 请求已被接受。若响应中提供了运行链接，可直接打开 |
| `401` | 检查令牌是否过期、被撤销，或缺少 `Bearer ` 前缀 |
| `403` | 检查令牌的仓库范围、Actions 写权限和响应中的限制说明 |
| `404` | 核对仓库路径、工作流文件名、请求方法及令牌能否访问该仓库 |
| `422` 且提示 `Actions has been disabled for this repository` | 仓库级 Actions 已停用。先查看该仓库 Actions 页面的提示，恢复后再测试 |
| 其他 `422` | 查看响应的 `message` 和 `errors`，核对分支 `ref`、JSON 及工作流是否支持 `workflow_dispatch` |
| 外部服务没有执行记录 | 检查激活状态、时区、到期设置和[连续失败停用规则](https://cron-job.org/en/faq/) |

若仓库设置已启用，但仍收到 GitHub 的停用提示，请查阅 [GitHub 对仓库及账号限制的说明](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository#about-github-actions-permissions-for-your-repository)。单凭 `422` 无法确定是谁关闭了 Actions。

[旧版 API](https://docs.github.com/en/rest/actions/workflows?apiVersion=2022-11-28#create-a-workflow-dispatch-event) 允许添加 `"return_run_details": true` 获取运行详情。[2026-03-10 版](https://docs.github.com/en/rest/actions/workflows?apiVersion=2026-03-10#create-a-workflow-dispatch-event) 直接返回 `200` 和运行详情，不再接受该参数。

## 可选的命令行验证

也可以用下面的命令单独测试 GitHub 接口。先在本机安全设置 `CHECKIN_TRIGGER_TOKEN`，再替换仓库地址中的 `OWNER/REPO`。如果外部测试已经成功，无需重复执行。

```bash
curl --include --request POST \
  --header "Accept: application/vnd.github+json" \
  --header "Authorization: Bearer ${CHECKIN_TRIGGER_TOKEN:?请先设置触发令牌}" \
  --header "X-GitHub-Api-Version: 2022-11-28" \
  --header "Content-Type: application/json" \
  --data '{"ref":"main"}' \
  https://api.github.com/repos/OWNER/REPO/actions/workflows/checkin.yml/dispatches
```

## 两次触发撞在一起怎么办

签到工作流使用同一个 `checkin` 并发组。正在执行的任务会继续，默认只保留一个等待中的任务，更新的请求可能替换旧的等待项。详见 [GitHub 并发规则](https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency)。

后续运行会尝试恢复当天缓存。已确认的账号通常会跳过，未完成的账号会重试。AnyRouter 在早上 8 点后会复查凌晨确认过的账号。缓存未恢复时，也可能再次查询平台。
