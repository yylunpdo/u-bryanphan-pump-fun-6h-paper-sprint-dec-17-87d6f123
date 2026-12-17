"""Paper-only sprinter for the Dec 17 six-hour pump.fun replay.

Idea in one breath: only touch coins in their first breaths, when a
couple of separate buyers have shown up and nobody has sold yet, risk a
crumb (never above the reserve cap), then leave fast -- a pop, a
trailing give-back, a hard stop, or a short clock, whichever speaks
first.  A pacing ladder loosens the entry sieve late in the window if
too few round trips are banked for the twenty-coin guardrail.

No real funds, no wallet, no network: the harness feeds batches and
this file answers with paper orders, deterministically.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bot

LAMPORTS = 1_000_000_000
MIN_TICKET = 10_000_000            # guardrail floor: 0.01 SOL a round trip
TOP_TICKET = 25_000_000            # our own ceiling per coin, 0.025 SOL
FEE_DRAG = 0.0125                  # curve fees, both protocol and creator
WINDOW_SLOTS = 54_000              # six hours at roughly 0.4s a slot

# Exit ladder, as multiples of what a position cost.
POP_TARGET = 1.45
HARD_FLOOR = 0.62
TRAIL_ARM = 1.06
TRAIL_KEEP = 0.985
HOLD_LIMIT = 220                   # slots before the clock sells for us


class CoinNote:
    """What we have watched one mint do since it first crossed us."""

    __slots__ = ("born", "buyers", "sellers", "bought", "sold", "taps")

    def __init__(self, slot):
        self.born = slot
        self.buyers = set()
        self.sellers = set()
        self.bought = 0
        self.sold = 0
        self.taps = 0


class Sprinter:
    def __init__(self):
        self.notes = {}
        self.tried = set()          # every mint we ever sent a buy for
        self.closed = set()         # mints whose sell we already sent
        self.peak = {}              # best marked value per held mint
        self.entered_at = {}        # slot our buy was decided
        self.first_slot = None

    # -- watching -----------------------------------------------------
    def watch(self, batch):
        for ev in batch.get("events") or ():
            mint = ev.get("mint")
            if not mint:
                continue
            note = self.notes.get(mint)
            if note is None:
                note = self.notes[mint] = CoinNote(ev.get("slot") or 0)
            kind = ev.get("event")
            if kind == "CreateEvent":
                note.born = ev.get("slot") or note.born
            elif kind == "TradeEvent":
                note.taps += 1
                amount = int(ev.get("sol_amount") or ev.get("quote_amount") or 0)
                who = ev.get("user") or ""
                if ev.get("is_buy"):
                    note.buyers.add(who)
                    note.bought += amount
                else:
                    note.sellers.add(who)
                    note.sold += amount

    # -- pricing ------------------------------------------------------
    @staticmethod
    def marked_value(curve, tokens):
        """Lamports a full sell would roughly fetch, fees included."""
        vt = curve.virtual_token_reserves
        vq = curve.virtual_quote_reserves
        if vt <= 0 or vq <= 0 or tokens <= 0:
            return 0
        gross = tokens * vq // (vt + tokens)
        return int(gross * (1.0 - FEE_DRAG))

    # -- exits --------------------------------------------------------
    def exits(self, state):
        orders = []
        for mint in sorted(state.positions):
            if mint in self.closed:
                continue
            held = state.positions[mint]
            curve = state.curves.get(mint)
            if curve is None or held.cost_lamports <= 0:
                continue
            value = self.marked_value(curve, held.token_amount)
            ratio = value / held.cost_lamports
            best = max(self.peak.get(mint, ratio), ratio)
            self.peak[mint] = best
            age = state.slot - self.entered_at.get(mint, state.slot)
            leave = (
                curve.complete
                or ratio >= POP_TARGET
                or ratio <= HARD_FLOOR
                or (best >= TRAIL_ARM and ratio <= best * TRAIL_KEEP)
                or age >= HOLD_LIMIT
            )
            if leave:
                self.closed.add(mint)
                orders.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": held.token_amount,
                    "max_slippage_bps": 2000,
                })
        return orders

    # -- entries ------------------------------------------------------
    def sieve(self, elapsed, banked):
        """Sieve knobs: age, taps, buyers, sellers, band, ticket, inflow."""
        if elapsed > 40_000 and banked < 22:
            return 320, 26, 1, 3, (0.5, 7.0), 20_000_000, 400_000_000
        if elapsed > 27_000 and banked < 16:
            return 180, 16, 2, 2, (0.7, 5.0), 22_000_000, 600_000_000
        if elapsed > 14_000 and banked < 9:
            return 120, 11, 2, 1, (0.9, 4.0), 24_000_000, 800_000_000
        return 70, 7, 2, 0, (1.2, 3.2), TOP_TICKET, 1_000_000_000

    def entries(self, state, room):
        banked = len(self.closed) + len(state.positions)
        elapsed = state.slot - (self.first_slot or state.slot)
        max_age, max_taps, min_buyers, max_sellers, band, ticket, inflow = \
            self.sieve(elapsed, banked)
        hopeful = []
        for mint, note in self.notes.items():
            if mint in self.tried or mint in state.positions:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete or curve.created_slot is None:
                continue
            age = state.slot - curve.created_slot
            if age < 0 or age > max_age or note.taps > max_taps:
                continue
            if not (min_buyers <= len(note.buyers) <= 4):
                continue
            if len(note.sellers) > max_sellers or note.sold > note.bought // 3:
                continue
            if note.bought < inflow:
                continue
            reserve = curve.real_quote_reserves / LAMPORTS
            if not (band[0] <= reserve <= band[1]):
                continue
            cap = state.max_buy_lamports(mint)
            stake = min(cap, ticket)
            if stake < MIN_TICKET:
                continue
            if stake + state.tx_fee_lamports() > state.free_cash_lamports():
                continue
            # Prefer fresh coins with several distinct buyers already in.
            score = (len(note.buyers) * 1000 - age * 4 - note.taps * 25)
            hopeful.append((-score, mint, stake))
        hopeful.sort()
        orders = []
        for _, mint, stake in hopeful[:room]:
            self.tried.add(mint)
            self.entered_at[mint] = state.slot
            orders.append({
                "side": "buy",
                "mint": mint,
                "quote_lamports": stake,
                "max_slippage_bps": 900,
            })
        return orders

    # -- one batch ----------------------------------------------------
    def decide(self, state, batch):
        if self.first_slot is None:
            self.first_slot = state.slot
        self.watch(batch)
        # Forget coins long past any sieve age so the note book stays
        # small across a six-hour stream; held coins are never dropped.
        if len(self.notes) > 4000:
            stale = [m for m, n in self.notes.items()
                     if state.slot - n.born > 900 and m not in state.positions]
            for mint in stale:
                del self.notes[mint]
        orders = self.exits(state)
        slots_free = 5 - state.committed_position_count()
        # A sell sent this batch frees its chair only once it fills, so
        # count chairs conservatively and never breach the five cap.
        if slots_free > 0 and len(orders) < 16:
            orders.extend(self.entries(state, min(slots_free, 16 - len(orders))))
        return orders[:16]


BOT = Sprinter()


def on_batch(state, batch):
    return BOT.decide(state, batch)


if __name__ == "__main__":
    makefun_bot.run(on_batch)
