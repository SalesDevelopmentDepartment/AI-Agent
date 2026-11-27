from __future__ import annotations


def module(id: str, code: str, name: str, layer: str, phase: int, status: str, *, question: str, summary: str,
           metric: str, channel: str, inputs: list[str], outputs: list[str], flow: list[tuple[str, str]],
           source: list[str], built: list[str] = (), pending: list[str] = (), trigger: str = "",
           deps: list[str] = ()) -> dict:
    return {
        "id": id, "code": code, "name": name, "layer": layer, "phase": f"Tahap {phase}", "phase_no": phase,
        "status": status, "question": question, "summary": summary, "metric": metric, "channel": channel,
        "inputs": list(inputs), "outputs": list(outputs),
        "flow": [{"name": a, "desc": b} for a, b in flow],
        "source": list(source), "built": list(built), "pending": list(pending), "trigger": trigger, "deps": list(deps),
    }
