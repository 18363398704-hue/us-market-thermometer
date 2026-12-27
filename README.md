# 美股市场温度计 V1.1

## 内容
- `app.py`：Streamlit 看板，QQQ/VOO 双栏布局、VIX/VXN/Put-Call、周线策略、回撤监控、估值展示。
- `update_data.py`：下载并累积日线数据，生成 QQQ 周线信号和估值快照。
- `.github/workflows/daily_update.yml`：GitHub Actions 工作日定时更新并提交历史数据。
- `data/`：历史数据存储目录。

## 部署步骤
1. 解压 ZIP，将 `app.py`、`update_data.py`、`requirements.txt`、`README.md`、`.github/` 和 `data/` 上传到 GitHub 仓库根目录。
2. Streamlit Community Cloud 继续使用仓库根目录的 `app.py`。
3. GitHub 仓库进入 Settings → Actions → General → Workflow permissions，设置为 **Read and write permissions**。
4. 进入 Actions，手动运行 **Daily US market data update**。首次运行后会生成 `data/daily_prices.csv`、`data/qqq_signals.csv`、`data/valuation_history.csv` 和 `data/latest_snapshot.json`。
5. 检查 Actions 成功并已提交数据，再刷新 Streamlit。

## 策略规则（按用户确认原样实现）
- 回调触发：连续三根已完成周K，每周收盘价都低于当周20周线和30周线；第三周收盘相对第一周收盘收益严格小于 -5%，即 `week3_close / week1_close - 1 < -0.05`。
- 重新买入：20周线上穿30周线，且周收盘同时高于两条均线。
- 不使用未完成的本周周K。

## 数据口径和限制
- 行情由 Yahoo Finance/yfinance 提供，可能延迟、限流或缺失。
- VOO 替代旧版 SPY。
- 情绪档位按 VIX/VXN 阈值分层；Put/Call Ratio 只显示原始读数，不杜撰分档阈值。档位倍数仅为观察参考，不是仓位建议。
- Forward PE 尽量读取 Yahoo Finance 字段；该字段可能缺失。
- 10年估值分位暂不伪造。要提供可信分位，需要接入可验证的历史估值序列数据源；当前缺失时显示“暂无数据”。
- 策略回撤曲线是根据周收盘和信号状态生成的监控曲线，不含真实成交、滑点和费用，不保证最大回撤低于25%。
- 定时任务按 UTC 22:30 工作日运行；夏令时/冬令时会影响与美股收盘的相对时间。更新使用当时最新已完成日线，节假日没有交易数据时不会伪造数据。

## 本地测试
```bash
pip install -r requirements.txt
python update_data.py
streamlit run app.py
```
