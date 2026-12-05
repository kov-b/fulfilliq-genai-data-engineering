"""Optional AWS adapter primitives. Default configuration never calls AWS."""

from fulfilliq.adapters.gate import AdapterClosedError, GateDecision, decide_gate

__all__ = ["AdapterClosedError", "GateDecision", "decide_gate"]
