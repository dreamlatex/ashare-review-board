# A 股短线复盘看板

[打开在线演示](https://dreamlatex.github.io/ashare-review-board/) · [行情接口说明](https://akshare.akfamily.xyz/data/stock/stock_quote.html) · [板块与人气接口说明](https://akshare.akfamily.xyz/data/stock/stock_board.html)

**公开网页只展示模拟数据。** 点击「盘中回放」播放 6 个时点，也可以直接点选时间。日期菜单可切换另一天，查看只有一份人气榜时的界面。点击股票名展开详情，在涨停池与人气榜之间跳转。CSV 仅导出当前视图的筛选结果，模拟文件以“模拟”开头。

演示中的股票、日期、排名、分时和指标仅用于展示功能，不对应真实交易日行情。请勿据此交易。

## 两种运行方式

| 用途 | 页面从哪里读数据 | 更新方式 |
| --- | --- | --- |
| GitHub Pages 演示 | `docs/mode.js` 中的模拟快照 | 点击回放，或手动选时点 |
| 本机复盘 | `view.py` 读取项目目录之外的快照 | `collect.py` 单次或定时采集，浏览器自动检查 |

GitHub Pages 仅发布 `main` 分支的 `docs/`。本仓库没有自动采集或推送真实行情的工作流。看板没有下单能力，不读取券商账户。不要把凭据或真实行情放入公开仓库。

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

在浏览器打开 [本机复盘看板](http://127.0.0.1:8756/)。服务只监听本机回环地址。退出时在两个终端分别按 Ctrl+C。电脑关闭或采集进程停止后，快照不会更新。

## 交易日和归档

- `--now` 立即采集一次。盘前或休市时回查上一个交易日，不把当前人气榜、概念板块拼到历史交易日。
- `--watch 10` 每 10 分钟检查一次。可改为 `--watch 5`。时间按北京时间计算，自动采集窗口为 09:30 至 11:40、13:00 至 14:59、15:05 至 17:59。收盘后首次成功的主池快照会固定归档，后续复用。若该次人气榜缺失，归档会保留缺失状态。
- 2026 年按[上交所休市安排](https://www.sse.com.cn/disclosure/dealinstruc/closed/)判断，后续年度依赖外部交易日历。日历缺失或覆盖不足时停止该轮采集。
- 默认输出目录为仓库的同级目录 `ashare-local-data/`。可给两条命令指定相同的 `--output` 项目外路径。同一目录只运行一个采集进程。
- `latest.json` 为最后一次成功采集的快照，`index.json` 列出归档日期，`history/YYYY-MM-DD.json` 为每日收盘归档。盘中仅更新最新快照，不保存完整分时轨迹。
- 页面启动时立即读取，盘中约每分钟检查文件，其余时段约每 5 分钟检查。选定历史日期后暂停自动切换，选「跟随最新」恢复。页面刷新不会强制上游更新。主池获取失败保留上次快照，缺失值显示为短横线，长时间未更新会提示。
- 若想在关机后继续自动采集，需要另行部署常驻进程或受访问控制的定时任务。公开 Pages 无法依靠个人 GitHub 登录状态保护行情 JSON。

## 字段和口径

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

测试覆盖交易日与收盘边界、跨日拒绝、字段转换、故障保留旧快照、历史归档、只读目录边界、各视图渲染、切换时点、搜索筛选和缺失数据。真实接口的网络可用性需要在实际运行环境中单独验证。
