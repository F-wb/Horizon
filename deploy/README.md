# 盛大 91 定制部署（Horizon 二开改造）

本目录是 Horizon 在公司内网 10.10.2.91 `/opt/horizon` 的**二开定制部署工程**，
全部为**增量定制**：不修改上游源码（`src/` 保持与官方一致），升级时只需替换 `source/`。

- 上游基线：v2.1.0（746636a）实测通过；分支 `shengda/custom` 基于 fork `F-wb/Horizon`（上游 `Thysrael/Horizon`）
- 升级方式：`git archive <新commit> | tar -x -C /opt/horizon/source` 后重建镜像，本目录文件不动

## 目录与 /opt/horizon 的映射

| 本目录 | 91 上路径 | 说明 |
|---|---|---|
| `deploy/Dockerfile` | `/opt/horizon/Dockerfile` | 基于上游 uv 镜像构建，入口为 `daily.py`，非 root（10001） |
| `deploy/compose.yaml` | `/opt/horizon/compose.yaml` | 加固部署：read_only、cap_drop ALL、CPU/内存/PID 限额、tmpfs |
| `deploy/daily.py` | `/opt/horizon/daily.py` | 每日 08:00(CST) 调度器 + `--now` 手动执行 + preflight 门禁 |
| `deploy/custom/` | `/opt/horizon/custom/` | 注入式 monkey patch（见下） |
| `deploy/profiles/` | `/opt/horizon/profiles/` | 定制 profiles（覆盖挂载至 `/app/profiles`） |
| `deploy/conf/config.example.json` | `/opt/horizon/conf/config.json` | 配置参考（凭据全部为 `${VAR}` 环境变量引用） |
| `deploy/scripts/` | `/usr/local/bin/` 等 | 运维脚本（备份、模型切换、profile 同步） |
| `deploy/amd_models.json` | — | AMD 端点模型清单快照（排查/选型参考） |

`source/` 为上游 GitHub tarball 解压目录（无 `.git`），`conf/.env` 含凭据，**均不入库**。

## 二开点清单

### 1. custom/ 注入式补丁

容器启动链：`daily.py` → 子进程 `python /app/custom/run_horizon.py`（`run_webhook_cli.py` 为 webhook 调试入口）
→ 先安装补丁，再调用上游 `src.main`。

- **`dingtalk.py`**：包装 `WebhookNotifier`
  - `_render_request_components`：为钉钉机器人 URL 追加加签参数（`DINGTALK_SECRET`）
  - `notify`：日报 summary 超过 `DINGTALK_MAX_MESSAGE_BYTES`（默认 16000 字节）时按 `\n---\n` 分片推送，段间 1.5s；**透传上游 `budget` kwarg**（上游 2.1.0 新增签名，升级时需回归此点）
- **`provider_chain.py`**：包装 `ChainedAIClient.__init__`，跳过未配置 API Key 的备用模型，避免备用模型把请求打挂
- **`openai_responses.py`**：OpenAI Responses（`/responses`）协议适配（`OPENAI_API_MODE=responses` 开启）。
  **已停用**（ChatGPT 通道下线、全量改用 AMD 端点后不再启用），代码保留备用

### 2. profiles/ 定制（相对上游 profiles/）

- 新增 `ai-news`（AI 新闻雷达，上游无此 profile）
- `finance-news` / `tech-news` 的 `enrichment` 去掉 `web_search` 工具（DDGS 超时 17s+ 拖慢运行，保留 `history_search`）
- 各 profile 的 `display_names` 收敛为 `zh/ru/ar`（去掉上游新增的 fr/pa/si，日报语言只输出 `zh`）
- 移除 `science-news`（91 未启用）

### 3. AI 配置口径

- 全量 AMD 端点（`developer.amd.com.cn/radeon/api/v1`），`ai.languages` 仅 `["zh"]`
- 模型链（`scripts/update_ai.py` 生成）：主 `DeepSeek-V4.1-Flash`（`${AMD_MODEL}`），备用
  `Qwen4-35B-A3B`、`GLM-5.3-Flash`、`Qwen3.8-27B`、`DeepSeek-V4-Flash`、`MiMo-V2.6-Flash`
- 投递：钉钉加签 webhook（`HORIZON_WEBHOOK_URL` + `DINGTALK_SECRET`）+ QQ 邮箱（`SMTP_SERVER`/`EMAIL_ADDRESS`/`EMAIL_PASSWORD`，收件人 `data/subscribers.json`）

## 凭据口径（硬红线）

`conf/.env` 与服务端 `data/` 一律不入库。`.env` 需要的键（示例值见上游 `.env.example` 与 `conf/config.example.json` 引用）：

```
AMD_BASE_URL=  AMD_API_KEY=  AMD_MODEL=
HORIZON_WEBHOOK_URL=  DINGTALK_SECRET=
SMTP_SERVER=  EMAIL_ADDRESS=  EMAIL_PASSWORD=
```

## 部署 / 升级 / 备份

```bash
# 首次部署（91，/opt/horizon）
# 1) source/ 放上游源码解压 2) conf/config.json 与 conf/.env 按现场填写
# 3) 本目录文件铺平复制到 /opt/horizon 对应位置
docker compose build && docker compose up -d

# 手动立即执行一次（验证）
docker exec horizon python /app/daily.py --now

# 升级上游
# git archive <new_commit> | tar -x -C /opt/horizon/source  （替换旧 source）
# 同步更新 compose.yaml 的 image tag → docker compose build && up -d
# 回归点：WebhookNotifier.notify 签名（budget kwarg）与 _render_request_components 返回值结构

# 备份（每日 09:00 cron，保留 30 天）
bash /opt/horizon/scripts/horizon-backup.sh   # → /root/horizon-backups/horizon-YYYYMMDD.tar.gz
```
