# 商标/同名核查记录（原 PitchMind → 球场推演）

核查日期：2026-12-23。方法：公开网页检索（中英文各一轮）。
**这不是法律意见**；未查中国商标局（CNIPA）、USPTO、EUIPO
官方注册库，注册状态一律「未查到」，不得据此宣称可用。

## 结论先行

**同名同类冲突已存在，风险高。**「PitchMind」已被用于足球预测
付费订阅服务，与本项目类目高度重叠。对外分发/收费前必须先决策：
改名，或完成官方商标检索+法律意见。HOLD 维持期间仅内部使用。

## 检索发现（2026-12-23 网页检索）

| 名称 | 用途 | 来源 |
|---|---|---|
| PitchMind (pitchmind.live) | 足球预测/分析付费订阅，含概率、Expert Picks、比分估计；条款声明知识产权 | https://www.pitchmind.live/terms |
| PitchMind AI (thepitchmind.com) | AI 足球球探/球员情报平台，waitlist | https://www.thepitchmind.com/ |
| PITCHMIND Sp. z o.o. | 波兰软件公司（KRS 登记，软件出版） | https://krdf.pl/en/company/0001264927/pitchmind-sp-z-o-o |
| PitchMind (MSQ AI) | 销售对话引擎产品 | https://www.msqai.tech/products/pitchmind |
| PitchMind Games | 足球策略游戏（Football President） | https://flavjoshabani90.github.io/ |
| Pitchmind (pitchmindhq.com) | 足球教育平台（筹备中，第三方目录记录） | 检索结果记录，未直读官网 |

## 未查到

- CNIPA 中国商标注册/申请记录（第 9/35/41/42 类等相关类别）。
- USPTO / EUIPO 注册记录。
- pitchmind.live 运营主体、注册商标号、成立时间（未直读其主体信息）。
- 本项目中文名「足球赛事 AI 推演引擎」同名检索未做。

## 建议（待 Boss 决策）

1. 首选：对外前改名，新名先做 CNIPA+USPTO+域名三查再定。
2. 若保留：委托商标代理做官方检索与冲突意见，预算与主体先行；
   检索结论出来前不对外使用 PitchMind 品牌收费/分发。
3. 内部代码标识（com.pitchmind.desktop 等）改名成本低，
   与对外品牌决策同步处理即可。

## 决策记录（2026-12-24）

Boss 决策：对外名改用「球场推演」，全站对外面（页面标题/导航、
README 及 i18n、报告、当前文档、桌面 productName/publisher）已替换。

- 新名初筛：2026-12-24 公开网页检索未查到同名足球产品
  （候选「绿茵推演」「绿茵概率」「VerdantOdds」同样未查到同名，
  「盘口实验室」已有站点栏目在用已排除）。这只是网页初筛，
  **不是法律意见**；CNIPA/USPTO/EUIPO 官方注册检索仍未做，
  对外分发/收费前须完成官方检索。
- 保留的 PitchMind 仅限内部/历史标识：Python 包名 `pitchmind`、
  bundle id `com.pitchmind.desktop`、sidecar 二进制名、CSS 类名、
  桌面数据目录名、历史 Beta 安装包文件名（如
  `PitchMind-Setup-x64.exe`）、图片资产文件名、dated 历史
  plans/specs/archive 文档。均非对外品牌使用。
- README 品牌图片（pitchmind-hero.png 等 PNG）内嵌文字仍为旧名，
  待重新生成；hero SVG 文字已更新。
