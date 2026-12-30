class PermanentError(Exception):
    """Retrying will not help."""


class BudgetExceeded(PermanentError):
    pass


def status_of(error):
    code = getattr(error, "status_code", None) or getattr(error, "code", None)
    return code if isinstance(code, int) else None


def is_permanent(error):
    return isinstance(error, PermanentError) or status_of(error) in {400, 401, 403, 404}
