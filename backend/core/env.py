"""Environment readers with the same semantics as the TS backend's
`process.env.X ?? "default"` / `Number(...)` usage."""
import os


def env_str(name: str, default: str = "") -> str:
    """process.env.X ?? default — an empty string is a SET value (e.g. LLM_API_KEY=""
    means "LLM disabled"), so it is returned as-is."""
    v = os.environ.get(name)
    return default if v is None else v


def env_num(name: str, default: float) -> float:
    """Number(process.env.X ?? String(default)) — garbage parses to NaN, and NaN
    comparisons are False, matching TS behavior."""
    v = os.environ.get(name)
    if v is None:
        return float(default)
    try:
        return float(v)
    except ValueError:
        return float("nan")
