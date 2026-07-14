# TrustCV Backend-B

大学生可信简历系统的后端 B 模块。实现以《接口规范 V1.0》和数据库说明 V1.1 为硬约束，PRD 仅用于解释业务语义。

## 负责范围

Backend-B 拥有以下 7 张表及相应的 Router / Service / Repository / ORM / Migration / Tests：

- `credential_categories`
- `credential_templates`
- `credentials`
- `evidence_files`
- `review_records`
- `revocation_records`
- `correction_requests`

实现的 HTTP 范围包括分类、模板、凭证、证据、审核、撤销和更正的 32 个契约路径。凭证导入的 3 个路径已保留，但在 Backend-A 的 `task_records`、持久幂等和导入文件接口合并前明确返回 `503 INTEGRATION_NOT_READY`，不会静默伪造任务成功。

## 本地环境

项目只使用 `backend/.venv`。PowerShell 中执行：

```powershell
cd D:\TrustCV\backend
. .\.venv\Scripts\Activate.ps1
python -m pip check
```

本机没有 ODBC Driver 18 时，`DB_DIALECT=auto` 会自动使用 `.venv` 中的 `pymssql`；安装 Driver 18 后会优先使用接口文档建议的 `mssql+pyodbc`。FastAPI 日常连接使用 `trustcv_app`，Alembic 使用 `trustcv_migrator`，不会使用 `sa`。

复用现有 `sql_server` 容器，不创建新容器、不删除数据库：

```powershell
docker start sql_server
```

## 初始化和启动

当前提供的 TrustCV 数据库已经有 26 张表。Baseline Migration 会识别完整既有结构并只登记版本，不会重复建表：

```powershell
. .\.venv\Scripts\Activate.ps1
alembic heads
alembic upgrade head
alembic current
```

为了让 Backend-B 在 Backend-A 尚未合并时完成独立联调，可执行幂等的开发夹具。前四行外部目录数据只用于满足既有外键，正式合并后由 Backend-A 管理：

```powershell
python scripts\seed_demo_dependencies.py
python scripts\seed_demo_template.py
```

启动：

```powershell
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

文档地址：

- Swagger: `http://127.0.0.1:8000/api/docs`
- OpenAPI: `http://127.0.0.1:8000/api/openapi.json`
- ReDoc: `http://127.0.0.1:8000/api/redoc`
- Health: `http://127.0.0.1:8000/health`

## 自动化验证

```powershell
. .\.venv\Scripts\Activate.ps1
pytest
python scripts\smoke_backend_b.py
```

`pytest` 使用 SQLite 内存库和工作区临时目录，不污染 SQL Server。`smoke_backend_b.py` 使用真实 SQL Server，验证：

```text
读取分类 -> 创建凭证 -> 上传并校验 PDF -> 提交审核
-> 审核通过 -> 生成 canonicalHash -> 查询 APPROVED 凭证
```

## 独立开发身份

`ALLOW_DEV_AUTH=true` 时可用开发头覆盖身份；未传时默认学校管理员。生产环境强制关闭开发身份。

固定演示数据：

```text
institutionId = 11111111-1111-4111-8111-111111111111
collegeId     = 22222222-2222-4222-8222-222222222222
studentId     = 33333333-3333-4333-8333-333333333333
adminUserId   = 44444444-4444-4444-8444-444444444444
templateId    = 66666666-6666-4666-8666-666666666666
```

可用请求头：`X-User-Id`、`X-Institution-Id`、`X-College-Id`、`X-Roles`、`X-Permissions`。这些仅是 Backend-A JWT/RBAC 尚未合并时的开发适配器。

## 关键约束

- 对外 JSON 统一 lowerCamelCase，所有成功响应使用 Envelope。
- 所有业务主键为 UUID；时间按 UTC；SQL Server `rowversion` 转 Base64，并通过 ETag / If-Match 校验。
- 凭证只允许文档状态迁移；已发布凭证不可覆盖，只能撤销或创建更正版本。
- 模板 Schema 使用 JSON Schema 2020-12 校验，`claims` 禁止未定义字段。
- 规范化固定 UTF-8、NFC、排序键和紧凑 JSON，再计算 SHA-256。
- 证据文件校验扩展名、声明 MIME 和魔数，最大 20 MB，每凭证最多 10 个。
- 生产配置强制 MinIO；开发/测试可使用私有本地对象存储适配器。
- 撤销强制 `Idempotency-Key`；其他高风险写操作也支持幂等。
- `internalReason` 不进入公开 DTO；日志不记录密码、Token、私钥或文件内容。

## 合并点

以下接口位于 `app/integrations/`，其他成员接入时替换适配器，不修改 Backend-B 领域逻辑：

- Backend-A：`StudentDirectory`、认证 `Principal`、`AuditWriter`、`IdempotencyStore`、`CredentialImportTaskPort`
- Backend-C：`MerklePlacementReader`、`VerificationCacheInvalidator`、`CredentialReader`、`RootPublicationCredentialCommands`
- 基础设施：`ObjectStorage`（MinIO / 本地测试）

Backend-C 发布 Root 时必须通过 `mark_anchored` 命令边界把 `APPROVED` 改为 `ANCHORED`；不得直接更新 Backend-B ORM。新更正版本发布后把旧版本改为 `REPLACED` 的最终事务也应通过同一共享 UoW 合并。

