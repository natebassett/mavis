"""The error that stops Mavis from starting."""


class StartupError(Exception):
    """Raised when Mavis cannot start. The message tells the user what to do about it."""
