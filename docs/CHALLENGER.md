# 离线 challenger 比对：自研 DC vs penaltyblog

日期：2026-12-24。结论先行：**同数据下自研 Dixon-Coles 与
penaltyblog 的 1X2 概率平均绝对差 0.52pp，低于预设 2pp 裁决线；
维持自研核心进主仓，penaltyblog 不进运行时依赖。**

## 许可与隔离

- penaltyblog 为 MIT License，Copyright (c) Martin Eastwood；
  本次仅在隔离 venv 中离线运行比对，未复制其代码进本仓，
  运行时依赖仍为 4 个（fastapi/jinja2/pydantic/uvicorn）。
- 钉版本 `penaltyblog==1.14.0`，隔离环境在仓外
  （`~/workspace/.challenger-venv`，不提交）；比对脚本
  `scripts/challenger_compare.py` 延迟导入，缺包时明确报错退出，
  不影响主程序。
- 若未来评估进运行时，须先逐依赖许可/漏洞/体积审计（其运行时
  依赖约 22 个）并保留 MIT 版权与许可声明，另行批准。

## 方法

- 数据：与 `tests/test_builtin_model.py` 相同的合成联赛
  （seed 7，8 队，4 轮双循环共 224 场），两模型同数据拟合。
- 自研：`app/model_dc.py` 极大似然 + 岭先验收缩 + 时间衰减
  w=exp(-0.002·days_ago)，rho 剖面似然。
- challenger：penaltyblog `DixonColesGoalModel` 默认拟合
  （无时间衰减权重、无岭先验）。
- 指标：全部 56 个有序对阵的 1X2 三概率逐项绝对差
  （共 168 个差值）的均值与最大值。裁决线（PLA-397 方案预设）：
  平均绝对差 <2pp 则自研实现视为与成熟库等价，不引入运行时依赖。

## 结果（2026-12-24 实跑）

| 项 | 值 |
|---|---|
| penaltyblog 版本 | 1.14.0 |
| 训练场次 / 对阵 | 224 / 56 |
| 1X2 平均绝对差 | **0.005188（0.52pp）** |
| 1X2 最大绝对差 | 0.02061（2.06pp） |
| 最大差对阵 | 队4 主场 vs 队7，主胜：自研 0.3101 vs challenger 0.2895 |
| 自研 rho / 主场优势 | 0.05 / 0.188 |

差异来源（预期内）：自研的岭收缩与时间衰减会把极端强度往均值
拉，penaltyblog 为纯极大似然；合成数据强度梯度较大时两端对阵
差异最大。这不是对错问题，是先验选择问题；账本校准数据积累后
再裁决收缩强度。

## 局限

- 合成数据单一种子、单联赛规模，未覆盖真实数据的小样本/未见
  球队场景（penaltyblog 对未见球队抛错，自研有 L2 降级兜底，
  此项自研占优且已测）。
- 只比 1X2，未比比分网格全分布与拟合速度；速度在当前规模
  （224 场拟合秒级）非瓶颈。
- 比对不证明任一模型「更准」；准确率证据只来自赛前冻结账本
  的逐源校准（见 `docs/EVIDENCE.md`），样本 <100 不下结论。

## 复跑

```bash
python3 -m venv ~/workspace/.challenger-venv
~/workspace/.challenger-venv/bin/pip install "penaltyblog==1.14.0"
~/workspace/.challenger-venv/bin/python scripts/challenger_compare.py
```
