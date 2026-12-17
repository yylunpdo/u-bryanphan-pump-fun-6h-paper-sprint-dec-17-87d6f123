# Pump.fun 6H Paper Sprint (Dec 17): Free Entry, Top 10 Paid

[![make.fun bounty](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)
[![rank](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/yylunpdo/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/rank.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)
[![reward](https://make.fun/badge/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/yylunpdo/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123/reward.svg)](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)

A deterministic paper-trading bot for make.fun's pumpfun-replay
harness: 10 SOL of paper money, six hours of pump.fun bonding-curve
events, ranked by net PnL. Paper only -- no wallet, no real funds,
no network. Built for the 2.00 USDC top-10 bounty on
[make.fun](https://make.fun/bounty/u-bryanphan-pump-fun-6h-paper-sprint-dec-17-87d6f123)
(referral code `8ynwkz68` if you join through this entry).

## How it trades

- Watches newborn coins only: at most 70 slots old, at most 7 trades,
  two to four distinct buyers, no seller yet, at least 1 SOL already
  bought, and 1.2-3.2 SOL of real quote reserve.
- Risks a crumb per coin: the smaller of the harness size cap
  (1% of real reserve) and 0.025 SOL, never under the 0.01 SOL
  round-trip guardrail floor, at most five positions at once.
- Leaves fast, whichever speaks first: +45% pop target, -38% hard
  floor, a trailing exit armed at +6% that keeps 98.5% of the peak,
  or a 220-slot clock.
- Pacing ladder: if round trips banked fall behind the twenty-coin
  guardrail late in the window, the entry sieve loosens in three
  steps (older coins, more trades, wider reserve band, smaller
  ticket) so the minimum bar stays reachable.
- Pure standard-library Python in `main.py`, plus the kit's own
  `vendor/makefun_bot.py` shim. No clock, no randomness, no I/O
  beyond the harness protocol, so both graded runs agree byte for
  byte.

## Honest test results

A home-grown chronological replay over the kit's 24-hour dev dataset
(four 6-hour chunks; fills two slots late at the mint's next reserves;
1.25% curve fees a side plus 0.000105 SOL transaction fees an order;
five-position cap modelled) gave, per chunk:

| chunk | entries | paper PnL |
|-------|---------|-----------|
| 0 | 32 | +0.0122 SOL |
| 1 | 25 | -0.0345 SOL |
| 2 | 53 | -0.0093 SOL |
| 3 | 45 | +0.0063 SOL |

Mean -0.0063 SOL a chunk: negative on two of four chunks, written
down as measured. Variants tried and rejected on the same replay:
a +25% pop target (mean -0.0105 SOL), a 120-slot clock (-0.0314 SOL),
and a -25% hard floor (-0.0134 SOL); the trailing keep above is the
one change that helped, from 97% to 98.5% of peak. The entry counts clear the twenty-coin round-trip
guardrail in every chunk, which is what the pacing ladder is for;
whether the final six hours pay is luck this bot does not promise.

Protocol sanity: the first dev chunk (23,987 events in 12,940
batches) streamed into the real `main.py` twice from `cwd=/` produced
byte-identical replies (sha256
`374d4d3d7510f9a42b6379c59af374ff585f2af3831beaf3e9981c74b0b784f2`),
exit 0 both times; an empty batch plus done replies `orders: []`,
exit 0.

## Layout

- `main.py` -- the whole strategy.
- `vendor/makefun_bot.py` -- the kit's Python shim, copied unchanged.
- `LICENSE` -- MIT.
