# A 股短线复盘看板

[打开行情看板](https://dreamlatex.github.io/ashare-review-board/) · [模拟回放](https://dreamlatex.github.io/ashare-review-board/?demo=1) · [查看发布记录](https://github.com/dreamlatex/ashare-review-board/actions/workflows/market-pages.yml)

**首页展示最近一次成功采集的交易日快照。** 先核对顶部交易日、采集时间和数据缺失提示。点股票名称展开详情。可按行业、连板、开板情况筛选，点击表头排序。选择已归档交易日后，页面会暂停自动切换。选「跟随最新」恢复自动检查。

页面和历史记录公开可见。页面不提供下载、CSV 导出或下单功能。网页显示的数据仍可被访问、保存和复制。看板没有连接证券账户，不包含持仓、资金或交易记录。请勿在公开仓库中写入凭据。

## 云端运行

GitHub Actions 在托管运行器上采集，GitHub Pages 发布，个人电脑关机不影响任务。全部时间为北京时间。

| 时段 | 计划与处理 |
| --- | --- |
| 09:31 至 11:31、13:01 至 14:51 | 目标每 10 分钟采集一次，更新网页中的最新快照 |
| 15:06 | 采集收盘数据，将当日快照归档至独立的 `daily-history` 分支 |
| 15:23、15:47、16:15 | 缺少归档时重试收盘采集。已有归档时核对网页的最新快照、历史文件与日期列表，缺失、过旧或无法核实时用原归档重新发布 |
| 周末和已知休市日 | 不生成虚假的当日行情 |

- [定时任务](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)可能排队、延迟或漏跑，网页缓存也可能推迟展示。切勿以此页面作为秒级交易终端。
- 首次启动尝试回补前两个交易日的股池。补采的历史快照没有当时的人气榜和概念行情。盘后首次成功采集的人气排名反映采集时点，可能已不同于 15:00 的排名。
- 采集、校验或部署失败时，线上保留上次成功发布的版本。可在 Actions 中选择 **Market snapshots and Pages** 并手动运行。已归档的交易日优先复用历史文件。仅检查接口连通性可选 **Check data source**。
- 网站仅发布构建产物。Pages 的 Source 设为 GitHub Actions。归档分支只增量提交收盘快照，盘中没有逐时点历史回放。模拟入口中的两个日期和六个时点均为虚构示例。
- 工作流仅在本仓库的 `main` 上执行，使用默认 GitHub 令牌。构建任务拥有写入归档分支所需的仓库内容权限，部署任务只有 Pages 和 OIDC 所需的权限。

## 线上数据来源

| 内容 | 说明 |
| --- | --- |
| 涨停、炸板、跌停 | [东方财富股池，经 AKShare](https://akshare.akfamily.xyz/data/stock/stock_quote.html)。各池按接口覆盖范围统计，不代表所有 A 股的完整统计。 |
| 人气榜 | [东方财富人气排名](https://guba.eastmoney.com/rank/)，单榜模式。已入涨停池的标的优先使用同批股池数据。其余尝试用腾讯行情补充名称与涨幅，按代码、报价日期和价格关系核对，校验失败时保留缺失。 |
| 题材与行业 | 行业梯队取自涨停股所属行业。[新浪财经](https://finance.sina.com.cn/stock/)的概念涨幅前 12 名单独展示，未用板块涨幅推断个股涨停原因。 |
| 多榜演示 | 同花顺 1 小时、24 小时和雪球热股榜只在模拟版演示。真实榜单有效来源不足时，隐藏共振和分歧比较。 |

## 本机使用

建议用 Python 3.12。在仓库根目录打开终端。以下命令会由你在本机启动行情采集。使用前请核对数据来源的使用条件和访问权限。

### macOS 或 Linux

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python collect.py --now
.venv/bin/python collect.py --watch 10
```

保持上面的终端运行，在同一个项目目录另开终端启动只读页面。

```bash
.venv/bin/python view.py
```

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe collect.py --now
.\.venv\Scripts\python.exe collect.py --watch 10
```

在同一目录的第二个终端运行下方命令。

```powershell
.\.venv\Scripts\python.exe view.py
```

在浏览器打开 [本机复盘看板](http://127.0.0.1:8756/)。服务只监听本机回环地址。退出时在两个终端分别按 Ctrl+C。本机采集进程停止后，本机快照停止更新，云端任务独立运行。

## 本机交易日和归档

- `--now` 立即采集一次。盘前或休市时回查上一个交易日，不把当前人气榜、概念板块拼到历史交易日。
- `--watch 10` 每 10 分钟检查一次。可改为 `--watch 5`。时间按北京时间计算，自动采集窗口为 09:30 至 11:40、13:00 至 14:59、15:05 至 17:59。收盘后首次成功的主池快照会固定归档，后续复用。若该次人气榜缺失，归档会保留缺失状态。
- 2026 年按[上交所休市安排](https://www.sse.com.cn/disclosure/dealinstruc/closed/)判断，后续年度依赖外部交易日历。日历缺失或覆盖不足时停止该轮采集。
- 默认输出目录为仓库的同级目录 `ashare-local-data/`。可给两条命令指定相同的 `--output` 项目外路径。同一目录只运行一个采集进程。
- `latest.json` 为最后一次成功采集的快照，`index.json` 列出归档日期，`history/YYYY-MM-DD.json` 为每日收盘归档。盘中仅更新最新快照，不保存完整分时轨迹。
- 页面启动时立即读取，盘中约每分钟检查文件，其余时段约每 5 分钟检查。选定历史日期后暂停自动切换，选「跟随最新」恢复。页面刷新不会强制上游更新。主池获取失败保留上次快照，缺失值显示为短横线，长时间未更新会提示。

## 本机采集器默认字段和口径

| 项目 | 采集器实际处理 |
| --- | --- |
| 涨停、炸板、跌停 | 分别调用 `stock_zt_pool_em`、`stock_zt_pool_zbgc_em`、`stock_zt_pool_dtgc_em`。以来源股池覆盖范围为准。无法区分空池和上游故障时，主池不更新，辅助池标记缺失。 |
| 连板与开板 | 连板数与几天几板分开显示。按开板次数标记曾开板。疑似一字板是首末封均在 09:25 且开板次数为零的估计。 |
| 金额和时间 | 市值与封板资金按原始元值换算为亿元，涨幅按百分点。时间为采集开始时间，各接口返回的市场时点可能略有差异。首次使用请抽样核对金额单位及上游覆盖。 |
| 人气 | 默认 `stock_hot_rank_em`。可设置 `MARKET_XQ=1` 尝试加入雪球讨论榜，成功时两份榜单权重为 80% 与 20%。雪球讨论榜和雪球热股榜口径不同。演示中的同花顺 1 小时、24 小时及雪球热股榜未接入真实源。 |
| 板块 | 取东方财富概念涨幅前 12 名，尝试获取前 5 名成分并匹配涨停股。仅反映样本中的关联，不能作为涨停原因。 |
| 人气联动 | 人气股的涨跌停状态来自同日涨停池和跌停池代码匹配。不同来源的名次按榜长、权重加总。仅一份有效榜单时不计算共识度和共振。 |

公开接口可能因限流、网络、字段变更或上游数据可用范围而失效。历史股池接口只支持近期，人气榜按采集当时留存。请遵守 [AKShare 项目说明](https://github.com/akfamily/akshare/blob/main/docs/introduction.md) 和原始数据源的使用条款。代码可用不意味着取得了公开分发行情的授权。

## 离线验证

在仓库根目录运行，不访问真实行情。Python 测试使用 3.12，页面测试使用 Node.js 20 或更新版本。

```bash
python -m unittest discover -v
node test_ui.cjs
```

测试覆盖交易日与收盘边界、跨日拒绝、字段转换、故障保留旧快照、历史归档、只读目录边界、各视图渲染、切换时点、搜索筛选和缺失数据。线上采用独立的轻量采集模式。网络和数据源可用性以当次运行结果为准。
