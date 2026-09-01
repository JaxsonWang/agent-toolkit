# BugX Triage 使用说明

`bugx_api.py` 用于读取 BugX 缺陷列表、详情并执行已授权的状态流转。

## 配置 token

脚本按以下优先级读取认证信息：

1. 命令行参数 `--member-token`、`--member-login-token`
2. 当前进程环境变量
3. 当前工作目录的 `.env.local`
4. skill 目录的 `.env.local`
5. 当前工作目录的 `.env`
6. skill 目录的 `.env`

已有进程环境变量不会被 dotenv 文件覆盖，`.env.local` 中的同名配置优先于 `.env`，当前工作目录优先于 skill 目录。

推荐在项目根目录创建不会提交到 Git 的 `.env.local`：

```bash
cp .agents/skills/bugx-triage/.env.example .env.local
```

然后填写从已登录 BugX 请求中取得的值：

```dotenv
BUGX_MEMBER_TOKEN=your-member-token
BUGX_MEMBER_LOGIN_TOKEN=your-member-login-token
```

当前项目的 `.gitignore` 已通过 `*.local` 忽略 `.env.local`。不要把真实 token 写入已跟踪的根目录 `.env`、`.env.example`、源码、文档或提交记录。

也可以直接在 skill 目录创建本地配置，脚本会自动读取：

```text
.agents/skills/bugx-triage/.env.local
```

如需从其他位置加载配置，可显式指定文件：

```bash
python3 .agents/skills/bugx-triage/scripts/bugx_api.py list \
  --env-file ~/.config/bugx-triage.env \
  --project-id 313 \
  --state 9
```

## 常用命令

读取缺陷列表：

```bash
python3 .agents/skills/bugx-triage/scripts/bugx_api.py list \
  --project-id 313 \
  --state 9 \
  --output /tmp/bugx-list.json
```

读取列表中缺陷的详情：

```bash
python3 .agents/skills/bugx-triage/scripts/bugx_api.py details \
  --from-list /tmp/bugx-list.json \
  --output /tmp/bugx-details.json
```

输出详情摘要：

```bash
python3 .agents/skills/bugx-triage/scripts/bugx_api.py summary /tmp/bugx-details.json
```

将已确认修复的缺陷移动到待 QA 验收：

```bash
python3 .agents/skills/bugx-triage/scripts/bugx_api.py fixed \
  --project-id 313 \
  --table-ids 31011
```

状态变更只能在明确授权并完成验证后执行，执行后必须重新查询 BugX 确认状态。
