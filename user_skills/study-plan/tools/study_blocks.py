"""Example pure helper for future trusted integration; upload does not execute it."""


def split_minutes(total_minutes: int, block_minutes: int = 45) -> list[int]:
    """Split a study session into blocks without dropping the remaining minutes."""
    if total_minutes <= 0 or block_minutes <= 0:
        raise ValueError("Minutes must be positive")
    full, remainder = divmod(total_minutes, block_minutes)
    return [block_minutes] * full + ([remainder] if remainder else [])
