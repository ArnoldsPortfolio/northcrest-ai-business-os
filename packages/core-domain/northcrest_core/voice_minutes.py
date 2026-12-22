"""Whole voice minutes billed from a call duration."""


class VoiceMinutes:
    """A started second rounds up. Zero seconds bill nothing."""

    def billed(self, seconds: int) -> int:
        whole = int(seconds or 0)
        if whole <= 0:
            return 0
        return (whole + 59) // 60
