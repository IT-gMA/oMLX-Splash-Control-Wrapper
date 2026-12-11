from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

_PERCENT = re.compile(r"^(\d+(?:\.\d+)?)%$")
_SIZE = re.compile(r"^(\d+(?:\.\d+)?)(GiB|GB|MiB|MB|KiB|KB|TiB|TB|G|M|K|T|B)?$", re.IGNORECASE)
_FACTORS = {
    "K": 1024,
    "KB": 1000,
    "KIB": 1024,
    "M": 1024**2,
    "MB": 1000**2,
    "MIB": 1024**2,
    "G": 1024**3,
    "GB": 1000**3,
    "GIB": 1024**3,
    "T": 1024**4,
    "TB": 1000**4,
    "TIB": 1024**4,
    "B": 1,
}


def parse_residency(value: str) -> tuple[str, int | Decimal]:
    """Parse a Splash residency policy without floating-point arithmetic."""
    text = value.strip()
    lowered = text.lower()
    if lowered in {"inherit", "auto", "off"}:
        return lowered, 0

    percent_match = _PERCENT.fullmatch(text)
    if percent_match:
        percent = Decimal(percent_match.group(1))
        if not Decimal(5) <= percent <= Decimal(95):
            raise ValueError("resident percentage must be between 5% and 95%")
        return "percent", int(percent) if percent == percent.to_integral() else percent

    size_match = _SIZE.fullmatch(text)
    if not size_match:
        raise ValueError(f"invalid residency value: {value!r}")
    try:
        amount = Decimal(size_match.group(1))
    except InvalidOperation as exc:
        raise ValueError(f"invalid residency value: {value!r}") from exc
    if amount <= 0:
        raise ValueError("resident memory must be greater than zero")
    unit = (size_match.group(2) or "B").upper()
    return "bytes", int(amount * _FACTORS[unit])


def resolve_expert_memory(requested_bytes: int, expert_bytes: int) -> tuple[str, int | None]:
    """Resolve fixed routed-expert residency; only strictly over 95% is full resident."""
    if requested_bytes <= 0:
        raise ValueError("requested resident memory must be greater than zero")
    if expert_bytes <= 0:
        raise ValueError("routed-expert byte count must be greater than zero")
    if requested_bytes * 100 > expert_bytes * 95:
        return "off", None
    return "stream", requested_bytes
