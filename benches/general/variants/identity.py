"""A change that changes nothing: drift_check.py with it must report kl 0 and the same nll (a check of the checker)."""


def apply(model):
    return lambda: None
