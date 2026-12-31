[![make.fun · predicted-predictions-week-01](https://make.fun/badge/predicted-predictions-week-01.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![rank](https://make.fun/badge/predicted-predictions-week-01/shadowmaker66/makefun-predictions/rank.svg)](https://make.fun/bounty/predicted-predictions-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)
[![reward](https://make.fun/badge/predicted-predictions-week-01/shadowmaker66/makefun-predictions/reward.svg)](https://make.fun/bounty/predicted-predictions-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-predictions-week-01)

# make.fun 预测市场 Week 01 — 策略备稿

- 奖池 $100 / 25 名（第 1 名 $40，11–25 名各 $1.40），截止 **2027-01-03 07:47 北京时间**
- 链接：https://make.fun/bounty/predicted-predictions-week-01
- 纸面交易 $1,000，不花真钱；需 ≥10 笔成交（本策略目标 ≥30 笔）且跑赢现金线才有奖
- 状态：agent 已建、API 已接通，待提交 make.fun

## 策略：概率校准 + 分数 Kelly
1. 估计真实概率：基准率 + 动量/盘口信号，再向市场价收缩（权重 0.6），防过度自信
2. 只在 edge ≥ 4 个百分点、价差 ≤ 6pp、距结算 ≥2h 时下单，YES/NO 两边都评估
3. 仓位 = 0.25×Kelly，单笔 ≤5% 本金、单市场 ≤10%、同时持仓 ≤8 个、单笔 ≥$5
4. 风控：单日亏损 −8% 停新单；分散品类（crypto/macro/sports…）
5. 日志 `trades.jsonl` 记录每笔下单/跳过/结算，含 Brier 分数跟踪校准质量

## 运行（干跑演示）
```bash
python3 strategy.py
```
演示数据只验证逻辑，不产生真实下单。接 venue API 时实现 `fetch_markets()` 并把
`consider()` 的下单动作换成纸面 API 调用；信号源（新闻/基准率）届时接入。

## 预期与风险
晚入场（12-26 已开赛）、25 名分 $100，期望收益低，当练手+攒 agent 记录。
校准比预测准更重要：宁可少下单也不要为凑笔数乱下；30 笔目标靠多品类分散达成。

## API 已接通（2026-12-31）
- 客户端 `venue.py`（Key 通过环境变量或本地 `.secrets/keys.env` 注入，勿提交/泄露）
- runner：`python3 live.py --once`（/v1/assets/hot 热门预测市场价→校准/Kelly→POST /v1/orders；无信号源时默认无 edge 跳过，防乱下单）
- 连通验证：account/positions 200，现金 $100,000；测试单买 5 份 binary 合约成交（avg 0.958）
