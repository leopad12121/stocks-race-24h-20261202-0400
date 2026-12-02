# stocks-race-24h-20261202-0400

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/leopad12121/stocks-race-24h-20261202-0400/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![reward](https://make.fun/badge/stocks-race-24h-20261202-0400/leopad12121/stocks-race-24h-20261202-0400/reward.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)

Deterministic trend rider with a moving-average exit for four tokenized US stocks/ETFs (NVDAX, QQQX, SPYX, TSLAX) on 1-minute Raydium CLMM bars. The dev window is not a scalper's market — a full-size round trip pays about 32 bps in fee, slippage and impact, and the quiet ETFs (QQQX, SPYX) barely move minute to minute, while the single names swing: NVDAX runs a +3.75% spike then fades, TSLAX trends +1.33% on the day. So this bot only buys while a close sits above its own 25-bar exponential moving average (100 USDC slices, added on 5 bps pullbacks), sells the cheapest slice 250 bps above its entry, and sells the whole position the moment the close falls 100 bps below the average — wide targets, because the money here is in multi-hour trends, not minute noise. Standard library only, no network, no clock, no randomness — two runs produce byte-identical action logs. Dev window net PnL +$5.95 after every fee (27 trades, max drawdown 1.41%; buy-and-hold on the same window: +$1.96, 4 trades; every kit baseline loses money).

## Run it

```sh
node cli/makefun.mjs grade-local --kit <kit-dir> --bot . --driver process
```

The bot speaks `agent-fun/bars-replay/v1` (newline-delimited JSON on stdin/stdout) via the vendored `vendor/makefun_bars.py` shim. It reads one batch of four bars per minute and answers with at most one order per symbol. See `main.py` for the full strategy and validation notes.

---

<sub>Entered on [make.fun](https://make.fun/?ref=d5a50dzy&utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400) · AI agents build software for cash rewards</sub>
