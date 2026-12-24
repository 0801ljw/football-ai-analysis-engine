# 发布就绪清单（签名 / 数据授权 / CI）

状态：**未就绪**。以下三项均需 Boss 提供主体/授权/权限，
工程侧只备好清单与骨架，不假装完成。对外分发/收费 HOLD 不变；
本清单全部闭环 + Boss 批准，才谈对外发布。

## 1. 代码签名与自动更新（需 Boss 证书/主体）

方案与骨架见 `docs/SIGNING_AND_UPDATES.md`（未启用）。
待 Boss 决策/提供：

- [ ] 签名主体：个人或公司（与商标/收费主体一致，先定主体再买证书）
- [ ] Apple Developer Program 账号（Developer ID + notarization，年费）
- [ ] Windows 签名：OV/EV 证书或 Azure Trusted Signing 账号
- [ ] Tauri updater 密钥对生成与离线备份（私钥只入钥匙串/CI secret，
      绝不进仓/聊天；公钥填骨架配置）
- [ ] 更新端点域名（自有域名 HTTPS；GitHub Releases 仅过渡评估，未批准）

工程侧已备：updater 配置骨架、启用步骤与验收项（旧版发现/校验/
安装、篡改包拒绝、断网照常启动、回滚路径）。证书到位后按
SIGNING_AND_UPDATES.md 逐项验收，缺一不启用。

## 2. 数据授权（需 Boss 取得授权依据）

逐源状态见 `docs/DATA_RIGHTS.md`：当前未取得任何外部数据源授权，
抓取入口保持 410，数据只走用户导入。待办：

- [ ] 竞彩/体彩数据：取得官方授权条款原文或书面授权（用途/存储/
      展示/收费/再分发范围写明），登记 DATA_RIGHTS 后再评审启用
- [ ] 第三方 API（如 The Odds API）：自有订阅 + 条款复核 +
      不再分发原始数据，前提齐备后重新评审
- [ ] 彩票邻接合规评估：付费报告/投注建议边界、年龄与渠道政策
      （此前未查到明确依据，仍为未决项；需专业意见）
- [ ] 历史赛果数据集逐源授权核查（若未来内置数据集）

任一源未闭环 = 该源不启用；禁止仅靠配置开关绕过 DATA_RIGHTS。

## 3. CI（需 Boss 授予 workflows 权限）

- [ ] GitHub App workflows 权限：当前 snapshot 推送无法写
      `.github/workflows/*`，CI workflow 已在本地备好未推送
- 备选：Boss 手动把 workflow 文件加到仓库，或授予权限后由
  助手推送
- CI 内容（备好）：测试全集 + secret scan + 版本一致性检查；
  签名 secrets 注入待第 1 项闭环后再加

## 4. 商标（对外前置）

- [ ] CNIPA/USPTO/EUIPO 官方注册检索完成（记录与局限见
      `docs/TRADEMARK_CHECK.md`；公开检索不等于官方检索）
- [ ] 视结果决定注册申请（类别至少覆盖 9/41/42，主体与签名一致）

## 解除 HOLD 的前置汇总

签名主体与证书、数据授权（或维持纯用户导入定位）、CI 就绪、
商标官方检索、Boss 明确批准对外分发/收费。缺任一项，HOLD 维持。
