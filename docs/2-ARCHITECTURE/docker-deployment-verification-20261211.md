# Docker 部署链路验证报告

> 验证日期：2026-12-11  
> 代码版本：`master @ 19bf8af`  
> 验证范围：完整镜像构建、Compose 启动、数据库初始化/扩展、Nginx 静态页、后端健康检查  
> 结论：**镜像构建通过；部署链路部分通过。应用启动被本地无效 `ENCRYPTION_KEY` 阻塞，需用户修复本地 `.env` 后复验。**

---

## 1. 构建结果

执行：

```bash
make build
```

结果：**成功，exit code 0**。

| 镜像 | Image ID | 大小 |
|---|---|---:|
| `study-copilot-app:latest` | `9074126f75d0` | 2.65 GB |
| `study-copilot-db:latest` | `a42c7fd7fc6a` | 796 MB |

构建确认：

- 根 `.dockerignore` 生效，应用构建上下文约 9.21 MB，未包含宿主 `node_modules`、课堂引擎、缓存和毕业设计大目录。
- 前端 `npm ci` 与 `npm run build` 成功。
- 后端依赖安装成功。
- 自定义 PostgreSQL 镜像构建成功，`zhparser` 源码编译安装完成。
- 构建期间 npm 报告 28 个依赖审计漏洞（16 moderate / 11 high / 1 critical），未阻断构建，但应纳入依赖升级计划。

首次构建因文件沙箱无法写入 `~/.docker/buildx/activity` 失败；申请一次性本机访问权限后，同一构建命令成功。

---

## 2. Compose 启动与数据库

执行：

```bash
make up
docker compose up -d --wait --wait-timeout 180
```

结果：

- `study-copilot-db`：创建、启动、健康检查通过。
- `study-copilot-app`：创建并启动，Nginx 启动成功，但后端 Uvicorn 启动失败，容器健康检查最终为 `unhealthy`。
- 数据库 schema bootstrap 成功完成，日志显示 `versioned+upgrade`。
- 数据库中 `vector` 与 `zhparser` 扩展均已安装：

```text
vector
zhparser
```

数据库启动伴随 collation version mismatch 警告（镜像基础库与运行库版本不同），当前不影响扩展安装与 schema bootstrap；正式部署建议统一基础镜像或执行 `ALTER DATABASE study_copilot REFRESH COLLATION VERSION`。

---

## 3. 访问链路检查

| 检查项 | 结果 |
|---|---|
| Nginx 配置检查 `nginx -t` | 通过 |
| 前端首页 `GET http://127.0.0.1:8080/` | **HTTP 200**，返回 1575 字节 HTML |
| API 代理 `GET /health` | **HTTP 502**，后端未启动 |
| 数据库扩展 | `vector` / `zhparser` 均存在 |
| 容器健康检查 | `study-copilot-app` unhealthy |

前端静态资源与 Nginx 反向代理链路正常；后端启动失败导致健康检查不可用。

---

## 4. 阻塞原因

应用日志显示：

```text
ValueError: Fernet key must be 32 url-safe base64-encoded bytes.
ERROR: Application startup failed. Exiting.
```

根因是本地 `.env` 中的 `ENCRYPTION_KEY` 不是合法 Fernet Key。

自动修复尝试被安全策略 `secret.basename.env` 明确阻止；未读取、输出或修改任何密钥值。因此本轮**不能宣称完整部署链路已通过**。

---

## 5. 复验步骤

1. 用户在本地 `.env` 中生成合法 Fernet Key：

   ```bash
   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
   ```

2. 将生成的密钥写入 `ENCRYPTION_KEY`，确保根 `.env` 与 `backend/.env` 中至少 Compose 实际采用的那份有效。
3. 重新启动并等待健康：

   ```bash
   docker compose up -d --force-recreate app
   docker compose up -d --wait --wait-timeout 180
   curl -f http://127.0.0.1:8080/health
   ```

4. 预期：容器状态 `healthy`，`/health` 返回 JSON 且 `database` 探测成功。

---

## 6. 清理状态

验证容器与网络已停止并删除，数据卷保留：

```bash
docker compose down
```

未执行 `docker compose down -v`，避免删除用户数据卷。
