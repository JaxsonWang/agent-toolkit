# Swagger API 使用说明

`swagger_api.py` 从 Swagger 2.0 或 OpenAPI 3.x JSON 文档中查询接口、分组和请求/响应模型，不会调用文档中描述的业务接口。

## 推荐配置：项目根目录 `.env.local`

在实际使用该 Skill 的业务项目根目录复制示例配置：

```bash
cp .agents/skills/swagger-api/.env.example .env.local
```

然后编辑 `.env.local`：

```dotenv
SWAGGER_DOC_URL=http://example.com/v2/api-docs

# 文档使用 HTTP Basic 认证时填写
SWAGGER_USERNAME=your-swagger-username
SWAGGER_PASSWORD=your-swagger-password
```

确认业务项目的 `.gitignore` 包含：

```gitignore
.env.local
```

`.env.local` 用于本机配置和凭据，不应提交。`.env` 也能被脚本读取，但它经常被项目提交或共享，因此不推荐存放 Swagger 用户名、密码或 Token；`.env.example` 只能保存变量名和占位符。

如果文档不是 Basic 认证，而是 Bearer 或其他 `Authorization` 方案，改为：

```dotenv
SWAGGER_DOC_URL=https://example.com/v3/api-docs
SWAGGER_AUTHORIZATION=Bearer your-document-token
```

`SWAGGER_AUTHORIZATION` 与 `SWAGGER_USERNAME`/`SWAGGER_PASSWORD` 二选一。这里配置的是**读取 Swagger 文档的认证**，不是业务 API 登录后使用的 Token。

脚本按以下优先级取值：

1. 命令行 `--url`
2. 当前进程已有的环境变量
3. 当前工作目录的 `.env.local`
4. 当前工作目录的 `.env`

已有进程环境变量不会被 dotenv 文件覆盖。也可以用 `--env-file` 读取指定文件；此时不再自动读取当前目录的 `.env.local` 和 `.env`：

```bash
python3 .agents/skills/swagger-api/scripts/swagger_api.py \
  --env-file ~/.config/swagger-api.env \
  info
```

## 查询接口

在业务项目根目录运行已安装的 Skill 脚本：

```bash
# 文档概况、接口数量和分组统计
python3 .agents/skills/swagger-api/scripts/swagger_api.py info

# 列出全部接口或指定 Tag
python3 .agents/skills/swagger-api/scripts/swagger_api.py list
python3 .agents/skills/swagger-api/scripts/swagger_api.py list --tag '客户端（需要登录）'

# 搜索路径、摘要、描述和 operationId
python3 .agents/skills/swagger-api/scripts/swagger_api.py search 登录

# 查看接口以及递归引用的请求/响应模型
python3 .agents/skills/swagger-api/scripts/swagger_api.py \
  show /tMemberLogin.thtml \
  --method POST
```

在本仓库直接开发或验证时，将脚本路径换成：

```text
skills/swagger-api/scripts/swagger_api.py
```

## 一次性覆盖文档地址

不创建 dotenv 文件也可以直接传 URL：

```bash
python3 .agents/skills/swagger-api/scripts/swagger_api.py \
  --url https://example.com/v3/api-docs \
  search member
```

命令行只传文档 URL，不传用户名、密码或 Token，避免凭据进入 shell history。当前版本读取 JSON 文档；出现 YAML 文档的实际项目后再增加 YAML 支持。

## 安全说明

- 不要把真实用户名、密码或 Token 写入 `README.md`、`SKILL.md`、`.env.example` 或源码。
- HTTP Basic 只编码凭据，不加密传输；远程地址应优先使用 HTTPS。
- 接口示例值不等于生产默认值，业务接入仍应检查项目现有请求封装、认证来源和运行时行为。
