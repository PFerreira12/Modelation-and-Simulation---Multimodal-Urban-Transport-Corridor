"""Signal-group controller agent: turns priority requests into safe signal commands.

One controller per signal group (see ``src/model/signal_groups.py``). It is the only component
that produces signal commands, so every safety rule lives here and can be tested without SUMO:

1. Every command goes to all lights of the group, so they always switch together.
2. Only the phases listed in the group's ``min_green_s`` are modified; yellow and all-red phases
   always run in full.
3. No green is cut below the vehicle minimum (``min_green_s`` in the scenario) or below the
   pedestrian minimum of that phase in that group, whichever is longer.
4. A green extension is at most ``max_extension_s``. It is given only if it lets the bus through;
   otherwise it is refused (``too_late``) and reconsidered in the next step.
5. An extension may not keep another green waiting longer than ``max_cross_red_s``, counting the
   yellow and all-red that follow.
6. After an activation, no new one for ``lockout_s``; one active priority at a time.
7. When the bus has passed the last light that needs the phase (check-out), unused extension
   time is given back.

Cycle recovery (``cycle_recovery``): every command shifts the group away from its original
schedule by ``remaining_after - remaining_before`` seconds. The controller adds these shifts up
modulo the cycle (``drift_s``, positive = running late, at most half a cycle either way, because
being one full cycle late is the same as being on time) and, at the start of each green phase
without an active priority, shortens or lengthens that green within the same limits (rules 3-5)
to bring the drift back to zero. Without it, priorities would permanently shift the group's cycle
and break coordination with its neighbours.

Every decision is logged; a new row is written only when the decision for a bus, or the rival it
is compared with (S2), changes.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass

import mesa

from src.model.config import SafetyParams
from src.model.signal_groups import GroupPlan
from src.model.types import (
    BusState,
    PolicyEvent,
    PolicyLogRecord,
    PriorityRequest,
    RequestKind,
    SignalCommand,
    SignalState,
    Snapshot,
)

# Drift (s) below which a group counts as back on schedule. Remaining times are read as
# nextSwitch - now, which carries millisecond noise; corrections below 0.1 s have no effect at the
# 0.5 s step and would only fill the log.
_DRIFT_TOLERANCE_S = 0.1


@dataclass(frozen=True)
class _ActivePriority:
    """A granted priority that is still running."""

    request: PriorityRequest
    kind: RequestKind
    phase_index: int
    original_end_s: float  # when the phase would have ended without the priority


@dataclass(frozen=True)
class _Decision:
    event: PolicyEvent
    reason: str
    remaining_after_s: float


class TlsController(mesa.Agent):
    """Controller of one signal group.

    Args:
        model: The Mesa model the agent belongs to.
        plan: The group and the program its lights run.
        safety: Safety envelope parameters.
        step_length_s: SUMO step length (s). SUMO switches only at whole steps, so extensions are
            rounded up to whole steps; otherwise the drift would be counted wrongly.

    Attributes:
        group_id: Signal group ID.
        activations: Number of priorities granted so far.
        drift_s: How much later than its original schedule the group runs (s), modulo the cycle.
    """

    def __init__(
        self, model: mesa.Model, *, plan: GroupPlan, safety: SafetyParams, step_length_s: float
    ) -> None:
        super().__init__(model)
        self.group_id = plan.group.group_id
        self.activations = 0
        self.drift_s = 0.0
        self._plan = plan
        self._safety = safety
        self._step_length_s = step_length_s
        self._active: _ActivePriority | None = None
        self._last_activation_s: float | None = None
        self._last_green_s: dict[int, float] = {}
        self._last_phase_index: int | None = None
        self._last_logged: dict[str, tuple[PolicyEvent, str, str]] = {}

    def enforce(
        self, request: PriorityRequest | None, snapshot: Snapshot
    ) -> tuple[list[SignalCommand], list[PolicyLogRecord]]:
        """Process this step's request for this group.

        Args:
            request: The policy's request for this group, if any.
            snapshot: Frozen state of the corridor.

        Returns:
            Signal commands to apply now (in order; the last one for a light wins) and log rows.
        """
        now = snapshot.time_s
        signal = snapshot.signals[self.group_id]
        phase_started = signal.phase_index != self._last_phase_index
        self._last_phase_index = signal.phase_index
        if self._plan.can_change(signal.phase_index):
            self._last_green_s[signal.phase_index] = now
        buses = {bus.bus_id: bus for bus in snapshot.buses}
        commands: list[SignalCommand] = []
        records: list[PolicyLogRecord] = []
        if self._active is not None:
            signal = self._check_out(self._active, buses, signal, now, commands, records)
        self._forget_departed(buses)
        if phase_started and self._active is None and self._safety.cycle_recovery:
            signal = self._recover(signal, now, commands, records)
        if request is None or self._is_served(request, signal):
            return commands, records
        kind = self._kind(request, signal)
        decision = self._decide(request, kind, signal, now)
        before = signal
        if decision.event is not PolicyEvent.DENIED:
            self._activate(request, kind, signal, now)
            self._command(signal, decision.remaining_after_s, commands)
        self._log(records, now, request, kind, buses.get(request.bus_id), before, decision)
        return commands, records

    def _is_served(self, request: PriorityRequest, signal: SignalState) -> bool:
        """True if the bus already has a priority, or its green lasts long enough anyway."""
        if self._active is not None and self._active.request.bus_id == request.bus_id:
            return True
        return (
            signal.phase_index == request.phase_index
            and signal.remaining_s >= request.clear_time_s
        )

    @staticmethod
    def _kind(request: PriorityRequest, signal: SignalState) -> RequestKind:
        if signal.phase_index == request.phase_index:
            return RequestKind.EXTEND_GREEN
        return RequestKind.EARLY_GREEN

    def _command(
        self, signal: SignalState, remaining_after_s: float, commands: list[SignalCommand]
    ) -> SignalState:
        """Command every light, account for the drift it causes, and return the updated state."""
        commands.extend(
            SignalCommand(light.tls_id, remaining_after_s) for light in self._plan.group.lights
        )
        half_cycle_s = self._plan.cycle_s / 2
        drift_s = self.drift_s + remaining_after_s - signal.remaining_s
        self.drift_s = (drift_s + half_cycle_s) % self._plan.cycle_s - half_cycle_s
        return dataclasses.replace(signal, remaining_s=remaining_after_s)

    def _decide(
        self, request: PriorityRequest, kind: RequestKind, signal: SignalState, now: float
    ) -> _Decision:
        remaining = signal.remaining_s
        if request.rival is not None and not request.rival.won:
            return _Decision(PolicyEvent.DENIED, "rival", remaining)
        if self._active is not None:
            return _Decision(PolicyEvent.DENIED, "busy", remaining)
        if self._last_activation_s is not None:
            if now - self._last_activation_s < self._safety.lockout_s:
                return _Decision(PolicyEvent.DENIED, "lockout", remaining)
        if not self._plan.can_change(signal.phase_index):
            return _Decision(PolicyEvent.DENIED, "transition", remaining)
        if kind is RequestKind.EXTEND_GREEN:
            return self._extension(request, signal, now)
        return self._early_green(signal)

    def _extension(self, request: PriorityRequest, signal: SignalState, now: float) -> _Decision:
        steps = math.ceil((request.clear_time_s - signal.remaining_s) / self._step_length_s)
        extension = steps * self._step_length_s
        if extension > self._safety.max_extension_s:
            return _Decision(PolicyEvent.DENIED, "too_late", signal.remaining_s)
        if extension > self._cross_budget_s(signal, now):
            return _Decision(PolicyEvent.DENIED, "max_cross_red", signal.remaining_s)
        return _Decision(PolicyEvent.GRANTED, "", signal.remaining_s + extension)

    def _early_green(self, signal: SignalState) -> _Decision:
        remaining_after = self._min_remaining_s(signal)
        if remaining_after >= signal.remaining_s:
            return _Decision(PolicyEvent.DENIED, "min_green", signal.remaining_s)
        if remaining_after > 0:
            return _Decision(PolicyEvent.CLIPPED, "min_green", remaining_after)
        return _Decision(PolicyEvent.GRANTED, "", remaining_after)

    def _recover(
        self,
        signal: SignalState,
        now: float,
        commands: list[SignalCommand],
        records: list[PolicyLogRecord],
    ) -> SignalState:
        """At the start of a green phase, cancel as much drift as the envelope allows."""
        if abs(self.drift_s) < _DRIFT_TOLERANCE_S or not self._plan.can_change(signal.phase_index):
            return signal
        if self.drift_s > 0:  # running late: shorten this green, never below the minimum
            shortest = min(signal.remaining_s, self._min_remaining_s(signal))
            remaining_after = max(signal.remaining_s - self.drift_s, shortest)
        else:  # running early: lengthen this green
            budget = min(self._safety.max_extension_s, self._cross_budget_s(signal, now))
            remaining_after = signal.remaining_s + max(0.0, min(-self.drift_s, budget))
        if remaining_after == signal.remaining_s:
            return signal
        records.append(self._recovery_record(now, signal, remaining_after))
        return self._command(signal, remaining_after, commands)

    def _min_remaining_s(self, signal: SignalState) -> float:
        """Shortest allowed remaining time of the current green (vehicles and pedestrians)."""
        minimum_s = max(
            self._safety.min_green_s, self._plan.group.min_green_s[signal.phase_index]
        )
        return max(minimum_s - signal.spent_s, 0.0)

    def _cross_budget_s(self, signal: SignalState, now: float) -> float:
        """Green that may still be added before another green has been red for too long (s).

        A green that was never seen counts as red since the start of the simulation.
        """
        return min(
            (
                self._safety.max_cross_red_s
                - (now - self._last_green_s.get(other, 0.0))
                - signal.remaining_s
                - self._plan.intergreen_s(signal.phase_index, other)
                for other in self._plan.group.min_green_s
                if other != signal.phase_index
            ),
            default=float("inf"),
        )

    def _activate(
        self, request: PriorityRequest, kind: RequestKind, signal: SignalState, now: float
    ) -> None:
        self._active = _ActivePriority(request, kind, signal.phase_index, now + signal.remaining_s)
        self._last_activation_s = now
        self.activations += 1

    def _check_out(
        self,
        active: _ActivePriority,
        buses: dict[str, BusState],
        signal: SignalState,
        now: float,
        commands: list[SignalCommand],
        records: list[PolicyLogRecord],
    ) -> SignalState:
        """End the active priority when its bus no longer needs the phase or the phase is over."""
        request = active.request
        bus = buses.get(request.bus_id)
        passed = not self._still_needs(bus, request.phase_index)
        phase_over = signal.phase_index != active.phase_index
        if not (passed or phase_over):
            return signal
        before = signal
        if passed and not phase_over and active.kind is RequestKind.EXTEND_GREEN:
            give_back = min(signal.remaining_s, max(active.original_end_s - now, 0.0))
            if give_back < signal.remaining_s:
                signal = self._command(signal, give_back, commands)
        reason = "checked_out" if passed else "phase_ended"
        decision = _Decision(PolicyEvent.ENDED, reason, signal.remaining_s)
        self._active = None
        self._log(records, now, request, None, bus, before, decision)
        self._last_logged.pop(request.bus_id, None)
        return signal

    def _still_needs(self, bus: BusState | None, phase_index: int) -> bool:
        """True while a light of this group served by the phase is still ahead of the bus."""
        return (
            bus is not None
            and bus.approach is not None
            and bus.approach.group_id == self.group_id
            and bus.approach.phase_index == phase_index
        )

    def _forget_departed(self, buses: dict[str, BusState]) -> None:
        """Drop log memory of buses that no longer approach this group."""
        self._last_logged = {
            bus_id: key
            for bus_id, key in self._last_logged.items()
            if (bus := buses.get(bus_id)) is not None
            and bus.approach is not None
            and bus.approach.group_id == self.group_id
        }

    def _recovery_record(
        self, now: float, signal: SignalState, remaining_after_s: float
    ) -> PolicyLogRecord:
        return PolicyLogRecord(
            time_s=now,
            group_id=self.group_id,
            event=PolicyEvent.RECOVERY.value,
            bus_id="",
            line_type="",
            request_kind="",
            schedule_delay_s=None,
            load_pax=None,
            eta_s=None,
            phase_index=signal.phase_index,
            remaining_before_s=signal.remaining_s,
            remaining_after_s=remaining_after_s,
            extension_s=remaining_after_s - signal.remaining_s,
            reason=f"drift {self.drift_s:+.1f} s",
        )

    def _log(
        self,
        records: list[PolicyLogRecord],
        now: float,
        request: PriorityRequest,
        kind: RequestKind | None,
        bus: BusState | None,
        signal: SignalState,
        decision: _Decision,
    ) -> None:
        ended = decision.event is PolicyEvent.ENDED
        rival = None if ended else request.rival
        key = (decision.event, decision.reason, "" if rival is None else rival.rival_id)
        if not ended:
            if self._last_logged.get(request.bus_id) == key:
                return
            self._last_logged[request.bus_id] = key
        records.append(
            PolicyLogRecord(
                time_s=now,
                group_id=self.group_id,
                event=decision.event.value,
                bus_id=request.bus_id,
                line_type="" if bus is None else bus.line_type.value,
                request_kind="" if kind is None else kind.value,
                schedule_delay_s=None if bus is None else bus.schedule_delay_s,
                load_pax=None if bus is None else bus.load_pax,
                eta_s=None if ended else request.eta_s,
                phase_index=signal.phase_index,
                remaining_before_s=signal.remaining_s,
                remaining_after_s=decision.remaining_after_s,
                extension_s=decision.remaining_after_s - signal.remaining_s,
                reason=decision.reason,
                rival_id="" if rival is None else rival.rival_id,
                score=None if rival is None else rival.score,
                rival_score=None if rival is None else rival.rival_score,
                competition="" if rival is None else ("won" if rival.won else "lost"),
            )
        )
