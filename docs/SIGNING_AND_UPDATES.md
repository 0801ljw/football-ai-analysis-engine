# 签名与自动更新方案（未启用）

状态：**方案 + 配置骨架，未启用**。当前桌面包仍是未签名 Beta
（`bundle.createUpdaterArtifacts=false`，主配置无 updater 插件），
对外分发 HOLD 未解除。本文不构成发版批准。

## 目标形态

1. **macOS**：Developer ID Application 证书签名 + notarization 公证，
   hardened runtime；sidecar 二进制同样签名。
2. **Windows**：Authenticode 代码签名证书（OV/EV 或 Azure Trusted
   Signing），NSIS 安装包签名。
3. **自动更新**：Tauri v2 updater 插件，更新包用 Tauri minisign
   密钥对签名，客户端内置公钥校验后才安装。

## 密钥纪律（红线）

- 私钥（Developer ID、Authenticode、Tauri updater 私钥）**绝不进仓库、
  绝不进聊天/日志**；只放 CI secret store 或本机钥匙串，离线备份。
- 仓库里只允许出现**公钥**（updater pubkey）与证书指纹等公开信息。
- updater 私钥丢失 = 已发布客户端无法再验证新更新，只能换包重装；
  启用前必须完成离线备份与恢复演练。

## 启用步骤（逐项验收，缺一不启用）

1. 取得 Apple Developer / Windows 签名主体（个人或公司主体先决策，
   与商标/收费主体一致，见 `docs/TRADEMARK_CHECK.md`）。
2. 本机生成 Tauri updater 密钥对：
   `tauri signer generate`（私钥入钥匙串/CI secret，公钥填骨架）。
3. 按 `desktop/src-tauri/tauri.updater.conf.example.json` 把
   `plugins.updater` 合并进 `tauri.conf.json`：填真实公钥与
   HTTPS 更新端点（端点须为自有域名，禁止明文 HTTP）。
4. `Cargo.toml` 加 `tauri-plugin-updater`，`main.rs` 注册插件，
   capabilities 只给 updater 最小权限；`createUpdaterArtifacts=true`。
5. CI（需 workflows 权限）注入签名 secrets，构建签名+公证产物，
   生成 `latest.json` 更新清单并签名。
6. 验收：旧版客户端能发现、校验、安装新版；篡改更新包被拒绝；
   断网/端点不可达时应用照常启动；回滚路径（手动安装旧包）可用。
7. 同步更新 `desktop/INSTALL_BETA.md`，删除「未签名」警告文案
   前必须有真实签名产物验证记录。

## 未决

- 签名主体与商标主体未定（2026-12-24 已改名「球场推演」，原 PitchMind 同名冲突与新名初筛见商标核查记录；官方检索未做）。
- 更新端点域名未定；GitHub Releases 仅作过渡方案评估，未批准。
- 证书年费与公证流程未预算；HOLD 解除前不采购。
