"""Traffic-light controller agent: turns priority requests into safe signal commands.

One controller per controlled light. It is the only component that produces signal commands,
so every safety rule lives here and can be tested without SUMO:

1. Only green phases are modified; yellow and all-red phases always run in full.
2. Early green never cuts a green phase below ``min_green_s``.
3. A green extension is at most ``max_extension_s``.
4. An extension may not keep any other green phase waiting longer than ``max_cross_red_s``.
5. After an activation, no new one for ``lockout_s``; one active priority at a time.
6. When the bus passes the stop line (check-out), unused extension time is given back.

Cycle recovery (``cycle_recovery``): every command shifts the light away from its original
schedule by ``remaining_after - remaining_before`` seconds. The controller adds these shifts
up (``drift_s``, positive = running late) and, at the start of each green phase without an
active priority, shortens or lengthens that green within the same limits (rules 2-4) to bring
the drift back to zero. Without it, priorities would permanently shift the light's cycle and
break coordination with its neighbours.

Every decision is logged; a new row is written only when the decision for a bus changes.
"""

from __future__ import annotations

import dataclasses
from collections.abc import Sequence
from dataclasses import dataclass

import mesa

from src.model.config import SafetyParams
from src.model.types import (
    BusState,
    PolicyEvent,
    PolicyLogRecord,
    PriorityRequest,
    RequestKind,
    SignalCommand,
    SignalPhase,
    SignalState,
    Snapshot,
)

# Drift (s) below which a light counts as back on schedule. Remaining times are read as
# nextSwitch - now, which carries millisecond noise; corrections below 0.1 s have no effect at the
# 0.5 s step and would only fill the log.
_DRIFT_TOLERANCE_S = 0.1


@dataclass(frozen=True)
class _ActivePriority:
    """A granted priority that is still running."""

    request: PriorityRequest
    phase_index: int
    original_end_s: float  # when the phase would have ended without the priority


@dataclass(frozen=True)
class _Decision:
    event: PolicyEvent
    reason: str
    remaining_after_s: float


class TlsController(mesa.Agent):
    """Controller of one signalised intersection.

    Args:
        model: The Mesa model the agent belongs to.
        tls_id: SUMO traffic light ID.
        program: Phases of the light's static program, in order.
        safety: Safety envelope parameters.

    Attributes:
        activations: Number of priorities granted so far.
        drift_s: How much later than its original schedule the light runs (s).
    """

    def __init__(
        self,
        model: mesa.Model,
        *,
        tls_id: str,
        program: Sequence[SignalPhase],
        safety: SafetyParams,
    ) -> None:
        super().__init__(model)
        self.tls_id = tls_id
        self.activations = 0
        self.drift_s = 0.0
        self._program = tuple(program)
        self._safety = safety
        self._active: _ActivePriority | None = None
        self._last_activation_s: float | None = None
        self._last_green_s: dict[int, float] = {}
        self._last_phase_index: int | None = None
        self._last_logged: dict[str, tuple[PolicyEvent, str]] = {}

    def enforce(
        self, requests: Sequence[PriorityRequest], snapshot: Snapshot
    ) -> tuple[list[SignalCommand], list[PolicyLogRecord]]:
        """Process this step's requests for this light.

        Args:
            requests: Requests addressed to this light.
            snapshot: Frozen state of the corridor.

        Returns:
            Signal commands to apply now (in order; the last one for a light wins) and log rows.
        """
        now = snapshot.time_s
        signal = snapshot.signals[self.tls_id]
        phase_started = signal.phase_index != self._last_phase_index
        self._last_phase_index = signal.phase_index
        if self._program[signal.phase_index].is_green:
            self._last_green_s[signal.phase_index] = now
        buses = {bus.bus_id: bus for bus in snapshot.buses}
        commands: list[SignalCommand] = []
        records: list[PolicyLogRecord] = []
        if self._active is not None:
            signal = self._check_out(self._active, buses, signal, now, commands, records)
        self._forget_departed(buses)
        if phase_started and self._active is None and self._safety.cycle_recovery:
            signal = self._recover(signal, now, commands, records)
        for request in sorted(requests, key=lambda r: r.eta_s):
            if self._active is not None and self._active.request.bus_id == request.bus_id:
                continue  # already being served
            before = signal
            decision = self._decide(request, signal, now)
            if decision.event is not PolicyEvent.DENIED:
                self._activate(request, signal, now)
                signal = self._command(signal, decision.remaining_after_s, commands)
            self._log(records, now, request, buses.get(request.bus_id), before, decision)
        return commands, records

    def _command(
        self, signal: SignalState, remaining_after_s: float, commands: list[SignalCommand]
    ) -> SignalState:
        """Issue a command, account for the drift it causes, and return the updated state."""
        commands.append(SignalCommand(self.tls_id, remaining_after_s))
        self.drift_s += remaining_after_s - signal.remaining_s
        return dataclasses.replace(signal, remaining_s=remaining_after_s)

    def _decide(self, request: PriorityRequest, signal: SignalState, now: float) -> _Decision:
        remaining = signal.remaining_s
        if self._active is not None:
            return _Decision(PolicyEvent.DENIED, "busy", remaining)
        if self._last_activation_s is not None:
            if now - self._last_activation_s < self._safety.lockout_s:
                return _Decision(PolicyEvent.DENIED, "lockout", remaining)
        if not self._program[signal.phase_index].is_green:
            return _Decision(PolicyEvent.DENIED, "transition", remaining)
        if request.kind is RequestKind.EXTEND_GREEN:
            return self._extension(request, signal, now)
        return self._early_green(signal)

    def _extension(self, request: PriorityRequest, signal: SignalState, now: float) -> _Decision:
        extension = min(request.extension_s, self._safety.max_extension_s)
        reason = "max_extension" if extension < request.extension_s else ""
        cross_budget = self._cross_budget_s(signal, now)
        if extension > cross_budget:
            extension, reason = cross_budget, "max_cross_red"
        if extension <= 0:
            return _Decision(PolicyEvent.DENIED, reason, signal.remaining_s)
        event = PolicyEvent.CLIPPED if reason else PolicyEvent.GRANTED
        return _Decision(event, reason, signal.remaining_s + extension)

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
        if abs(self.drift_s) < _DRIFT_TOLERANCE_S or not self._program[signal.phase_index].is_green:
            return signal
        if self.drift_s > 0:  # running late: shorten this green, never below min green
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
        """Shortest allowed remaining time of the current green phase (min green rule)."""
        return max(self._safety.min_green_s - signal.spent_s, 0.0)

    def _cross_budget_s(self, signal: SignalState, now: float) -> float:
        """Green that may still be added before some other green phase waits too long (s)."""
        return self._safety.max_cross_red_s - signal.remaining_s - self._longest_wait_s(
            signal.phase_index, now
        )

    def _longest_wait_s(self, current_phase: int, now: float) -> float:
        """Longest time any other green phase has been waiting (since sim start if never seen)."""
        others = [
            index
            for index, phase in enumerate(self._program)
            if phase.is_green and index != current_phase
        ]
        return max((now - self._last_green_s.get(index, 0.0) for index in others), default=0.0)

    def _activate(self, request: PriorityRequest, signal: SignalState, now: float) -> None:
        self._active = _ActivePriority(request, signal.phase_index, now + signal.remaining_s)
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
        """End the active priority when its bus has passed or its phase is over."""
        request = active.request
        bus = buses.get(request.bus_id)
        passed = not self._is_approaching(bus)
        phase_over = signal.phase_index != active.phase_index
        if not (passed or phase_over):
            return signal
        before = signal
        if passed and not phase_over and request.kind is RequestKind.EXTEND_GREEN:
            give_back = min(signal.remaining_s, max(active.original_end_s - now, 0.0))
            if give_back < signal.remaining_s:
                signal = self._command(signal, give_back, commands)
        reason = "checked_out" if passed else "phase_ended"
        decision = _Decision(PolicyEvent.ENDED, reason, signal.remaining_s)
        self._active = None
        self._log(records, now, request, bus, before, decision)
        self._last_logged.pop(request.bus_id, None)
        return signal

    def _is_approaching(self, bus: BusState | None) -> bool:
        """True while the bus is in the network and this light is its next controlled one."""
        return bus is not None and bus.position is not None and (
            bus.position.next_tls_id == self.tls_id
        )

    def _forget_departed(self, buses: dict[str, BusState]) -> None:
        """Drop log memory of buses that no longer approach this light."""
        self._last_logged = {
            bus_id: key
            for bus_id, key in self._last_logged.items()
            if self._is_approaching(buses.get(bus_id))
        }

    def _recovery_record(
        self, now: float, signal: SignalState, remaining_after_s: float
    ) -> PolicyLogRecord:
        return PolicyLogRecord(
            time_s=now,
            tls_id=self.tls_id,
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
        bus: BusState | None,
        signal: SignalState,
        decision: _Decision,
    ) -> None:
        key = (decision.event, decision.reason)
        if decision.event is not PolicyEvent.ENDED:
            if self._last_logged.get(request.bus_id) == key:
                return
            self._last_logged[request.bus_id] = key
        ended = decision.event is PolicyEvent.ENDED
        records.append(
            PolicyLogRecord(
                time_s=now,
                tls_id=self.tls_id,
                event=decision.event.value,
                bus_id=request.bus_id,
                line_type="" if bus is None else bus.line_type.value,
                request_kind="" if ended else request.kind.value,
                schedule_delay_s=None if bus is None else bus.schedule_delay_s,
                load_pax=None if bus is None else bus.load_pax,
                eta_s=None if ended else request.eta_s,
                phase_index=signal.phase_index,
                remaining_before_s=signal.remaining_s,
                remaining_after_s=decision.remaining_after_s,
                extension_s=decision.remaining_after_s - signal.remaining_s,
                reason=decision.reason,
            )
        )
