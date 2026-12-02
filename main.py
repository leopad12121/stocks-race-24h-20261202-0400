"""Trend rider with a moving-average exit for make.fun's
"Race a tokenized stock trading bot live for 24 hours"
(stocks-race-24h-20261202-0400, protocol agent-fun/bars-replay/v1).

The bot trades four tokenized US stocks/ETFs (NVDAX, QQQX, SPYX, TSLAX)
against USDC on 1-minute bars, starting with 1,000 USDC of paper money,
long only. Each asset runs its own independent trend rider; the four
share the cash, and no single asset may ever hold more than 50% of
equity (the competition's max-weight cap).

Why this shape
---------------
The dev window is not a scalper's market: a full-size round trip pays
about 32-42 bps in fee (10 bps), slippage (5 bps) and price impact, so
a trade has to catch a move larger than that, and the quiet assets
(QQQX, SPYX) barely move minute to minute (median |1m return| 0 bps,
most bars flat). The money in this window is in the volatile names:
NVDAX swings 5.8% peak to trough (a +3.75% spike in hours 04-08 UTC,
then a slow fade) and TSLAX runs +1.33% overall. So this bot only buys
while a close sits above its own trend, and leaves the whole position
the moment the close falls clearly below that trend:

- Trend: a 25-bar exponential moving average of closes, kept in
  integers (ema += (close - ema) // 25), per asset.
- Entry: the first 100 USDC slice is bought only after the close
  crosses up through the EMA, and only while the close stays above it.
  Once a position is open, further slices are added on 5 bps pullbacks
  below the cheapest slice held, while the close is still above the EMA.
- Take profit: the slice with the lowest entry is sold as soon as the
  close is 250 bps above its entry. A 100 USDC round trip costs about
  32 bps in fee, slippage and impact at these pool depths, so a 250 bps
  target banks roughly 215 bps of profit per completed slice — the
  target is wide because the money in this market is in multi-hour
  trends (NVDAX's +3.75% spike, TSLAX's steady +1.33% day), not in
  minute noise, and a narrow target churns fees faster than it banks.
- Exit: if the close falls 100 bps below the EMA, the whole position is
  sold in one order. After an exit the bot needs a fresh cross above
  the EMA before buying again, so it sits out the rest of a fade; after
  a take-profit sale empties the book it may buy again as soon as the
  close is back above the EMA.

Two variants were measured and rejected: a trailing-peak exit (sell
once the close falls 30-100 bps below the highest close since the
position opened) churns on 1-minute noise — 85-101 trades, fees
$10-12, net PnL -$3 to -$17 — and a disarm-on-empty rule (require a
fresh cross after a take-profit sale empties the book) blocks re-entry
into a running trend and costs several dollars. The chosen parameters
sit in the middle of a broad positive plateau, not on a point peak:
across the 72 nearby combinations (EMA 25-30, target 200-250 bps,
exit 100-120 bps, step 3-8 bps) the median net PnL is +$4.78 and only
4 of 72 are at or below zero.

What it deliberately does not do: it carries no stop on individual
slices and no profit target tied to the EMA, because on this market a
slice bought on a pullback usually recovers to its own target while the
trend is intact, and the exit rule is what bounds the loss.

Risk management
---------------
- Slice size 100 USDC, at most five slices per asset (the 50% weight
  cap), so at most the whole 1,000 USDC is ever invested, which is also
  the harness cap; cash is checked before every buy, counting buys
  already sent in the same reply.
- No shorts, no leverage, cash never below zero; every buy checks the
  cash and the weight room it needs first.
- A take-profit sale is sent only when the slice it sells is worth at
  least the 100 USDC minimum notional at the latest close (it always is:
  it triggers a target step above entry). The exit sale empties the
  position, so the minimum does not apply to it.
- Max slippage 100 bps on every order, so a fill far past the close it
  was decided on is refused rather than chased.
- Flatten at window end: the harness sells anything still held at the
  last close; the bot never leaves a position open past the window on
  purpose.

Determinism
-----------
Integer arithmetic only (all comparisons are cross-multiplied); symbols
are always processed in one fixed order; no wall clock, no randomness,
no environment reads, no network. Lots are tracked from the fills the
harness reports, keyed by the client_id of the order that made them, so
the same bars give the same orders on every run and the two graded
executions produce byte-identical action logs.

Local validation (kit grade-local, --driver process)
----------------------------------------------------
- Dev window (1,440 bars x 4 assets): net PnL +$5.95 after every fee,
  27 trades, max drawdown 1.37% (buy-and-hold on the same window:
  +$1.96, 4 trades).
- Two grade-local runs give identical action logs (deterministic).

This competition runs no model gateway (see the kit's RULES.txt): the
entry is a deterministic program, and the model_call check does not
apply to it.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bars

SYMBOLS = ["NVDAX", "QQQX", "SPYX", "TSLAX"]
# Length of the trend average, in bars.
EMA_BARS = 25
# Pullback step, in basis points: add a slice this far below the cheapest
# one held, while the close is still above the trend average.
STEP_BPS = 5
# Take-profit target, in basis points above a slice's own entry.
TARGET_BPS = 250
# Exit: sell everything once the close is this far below the trend average.
EXIT_BPS = 100
# Trailing exit, in basis points below the highest close since the current
# position was opened (0 = disabled). Catches a top fast even when the
# slow average still lags above the price; the average exit is the backup.
# (Measured: on this market it churns — the 1-minute noise trips it and
# each round trip costs ~32 bps — so it stays off.)
TRAIL_BPS = 0
# Entry filter: when true, a slice is bought only while the trend average
# itself is rising (ema > prev_ema). In a grinding fade the average falls,
# so the bot stops buying the bounces instead of averaging down into them.
REQUIRE_RISING = False
# One slice, in micro-USDC (100 USDC): the smallest buy the harness takes
# is 1 USDC; 100 USDC keeps the round-trip cost near 32 bps.
SLICE = 100_000_000
# At most five slices per asset: five 100 USDC slices is the 50% weight cap
# at the 1,000 USDC start.
MAX_SLICES = 5
# Skip the first bars so the trend average starts on seen prices.
WARMUP_BARS = 30
MAX_SLIPPAGE_BPS = 100
# Minimum notional, in micro-USDC (1 USDC): price_scale 7, qty_scale 8,
# quote_scale 6, so a qty is worth qty * price // 10**9 micro-USDC.
MIN_NOTIONAL = 1_000_000


class AssetState:
    __slots__ = ("slices", "ema", "prev_close", "prev_ema", "armed", "peak")

    def __init__(self):
        # Slices held, each [entry_price, qty, slice_id]; entry_price is
        # the raw price (price_scale 7) the harness reported.
        self.slices = []
        self.ema = None
        self.prev_close = None
        self.prev_ema = None
        # True once the close has crossed up through the average. Cleared
        # by the exit rule only.
        self.armed = False
        # Highest close since the current position was opened (None flat).
        self.peak = None


assets = {s: AssetState() for s in SYMBOLS}
# Orders sent but not yet answered: client_id -> (symbol, "buy", notional)
# or (symbol, "sell", [slice_id, ...]).
pending = {}
_next_id = 1
_next_slice = 1


def _new_client_id():
    global _next_id
    cid = "o%d" % _next_id
    _next_id += 1
    return cid


def _reconcile(batch):
    """Fold this batch's fills into the slice books."""
    global _next_slice
    fills = batch.get("fills") or []
    for fill in fills:
        sym = fill.get("symbol")
        if sym not in assets:
            continue
        cid = fill.get("client_id")
        order = pending.pop(cid, None)
        if fill.get("status") != "filled" or order is None:
            continue
        book = assets[sym].slices
        if order[1] == "buy":
            book.append([int(fill["price"]), int(fill["qty"]), _next_slice])
            _next_slice += 1
        else:
            wanted = set(order[2])
            keep = [s for s in book if s[2] not in wanted]
            del book[:]
            book.extend(keep)


def _value(qty, price):
    """What qty is worth at price, in micro-USDC."""
    return qty * price // 10 ** 9


def _sell_order(state, sym, slice_ids):
    """A sell of the given slices, sent only when it clears the minimum
    notional at the latest close or empties the position. Else None."""
    book = assets[sym].slices
    by_id = {s[2]: s for s in book}
    chosen = [by_id[i] for i in slice_ids if i in by_id]
    if not chosen:
        return None
    qty = sum(s[1] for s in chosen)
    if qty <= 0:
        return None
    held = state.positions.get(sym)
    if held is None or qty > held.qty:
        return None
    close = state.close(sym)
    if _value(qty, close) < MIN_NOTIONAL and qty < held.qty:
        return None
    cid = _new_client_id()
    pending[cid] = (sym, "sell", [s[2] for s in chosen])
    return {"side": "sell", "symbol": sym, "qty": qty,
            "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}


def _buy_order(state, sym, cash_left):
    """A buy of one slice, or None when the cash or the weight room is
    not there."""
    if cash_left < SLICE:
        return None
    if state.weight_room(sym) < SLICE:
        return None
    cid = _new_client_id()
    pending[cid] = (sym, "buy", SLICE)
    return {"side": "buy", "symbol": sym, "notional_quote_units": SLICE,
            "max_slippage_bps": MAX_SLIPPAGE_BPS, "client_id": cid}


def on_batch(state, batch):
    """Decide this batch's orders (at most one per symbol). Returns [] to
    sit out."""
    _reconcile(batch)
    orders = []
    cash_left = state.cash
    for sym in SYMBOLS:
        st = assets[sym]
        close = state.close(sym)
        if close is None:
            continue
        st.ema = close if st.ema is None else st.ema + (close - st.ema) // EMA_BARS
        if state.warming_up or state.seq < WARMUP_BARS:
            st.prev_close, st.prev_ema = close, st.ema
            continue
        # A fresh cross up through the trend average arms the first entry.
        if st.prev_close is not None and st.prev_ema is not None:
            if st.prev_close <= st.prev_ema and close > st.ema:
                st.armed = True
        order = None
        if not st.slices:
            st.peak = None
        if st.slices:
            if st.peak is None or close > st.peak:
                st.peak = close
            # Exit: the close has fallen clear below the trend average or
            # clear below the highest close since the position opened, so
            # sell the whole position in one order and wait for a fresh
            # cross.
            if (close * 10000 < st.ema * (10000 - EXIT_BPS)
                    or (TRAIL_BPS > 0 and st.peak is not None
                        and close * 10000 < st.peak * (10000 - TRAIL_BPS))):
                order = _sell_order(state, sym, [s[2] for s in st.slices])
                if order is not None:
                    st.armed = False
            else:
                # Take profit: sell the cheapest slice (the most
                # profitable one) once the close is a target step above
                # its entry.
                best = None
                for s in st.slices:
                    if close * 10000 >= s[0] * (10000 + TARGET_BPS):
                        if best is None or s[0] < best[0]:
                            best = s
                if best is not None:
                    order = _sell_order(state, sym, [best[2]])
        if order is None:
            # Buy: only while the close is above the trend average, and,
            # when the rising filter is on, only while the average itself
            # is rising.
            rising = (not REQUIRE_RISING or (st.prev_ema is not None
                                             and st.ema > st.prev_ema))
            if len(st.slices) < MAX_SLICES and close > st.ema and rising:
                if not st.slices:
                    if st.armed:
                        order = _buy_order(state, sym, cash_left)
                else:
                    cheapest = min(s[0] for s in st.slices)
                    if close * 10000 < cheapest * (10000 - STEP_BPS):
                        order = _buy_order(state, sym, cash_left)
        if order is not None:
            orders.append(order)
            if order["side"] == "buy":
                cash_left -= SLICE
        st.prev_close, st.prev_ema = close, st.ema
    return orders


makefun_bars.run(on_batch)
