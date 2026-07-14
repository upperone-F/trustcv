# Backend-B 合并检查清单

1. Backend-A 覆盖 `get_current_principal`，关闭 `ALLOW_DEV_AUTH`。
2. Backend-A 提供学生目录、公共审计、数据库幂等和 `task_records` 任务适配器。
3. MinIO 配置完成后设置 `STORAGE_BACKEND=minio`；生产配置会拒绝本地存储。
4. Backend-C 只通过 `CredentialReader` 读取 DTO，通过共享事务命令标记发布状态。
5. 合并 Alembic 时只保留一个 head；本模块 revision 为 `20260714_0001`。
6. 合并前对比 `/api/openapi.json` 与接口规范，不能擅自修改已冻结字段。
7. 凭证导入 3 个接口从 `INTEGRATION_NOT_READY` 切换到 `CredentialImportTaskPort` 后，再标记联调完成。

