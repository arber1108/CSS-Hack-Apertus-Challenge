"""Router exceptions (own module so config and core can both use them)."""


class RouterError(RuntimeError):
    """The router is misconfigured, cannot reach the model or got an unusable answer."""
