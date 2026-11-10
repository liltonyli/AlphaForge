"""Volatile identity capability for offline Owner Sessions; never serialized."""


class OneTimePermit:
    __slots__ = ()

    def __repr__(self):
        return "<offline one-time permit>"

    def __copy__(self):
        raise TypeError("offline permits cannot be copied")

    def __deepcopy__(self, memo):
        raise TypeError("offline permits cannot be copied")

    def __reduce_ex__(self, protocol):
        raise TypeError("offline permits cannot be serialized")

    def __reduce__(self):
        raise TypeError("offline permits cannot be serialized")


class _PermitRegistry:
    def __init__(self):
        self._grants = {}

    def issue(self, grant):
        if self._grants:
            raise TypeError("one outstanding offline permit only")
        permit = OneTimePermit()
        self._grants[permit] = grant
        return permit

    def get(self, permit):
        # No candidate-provided hashing/equality methods enter the registry.
        if type(permit) is not OneTimePermit:
            return None
        return self._grants.get(permit)

    def consume(self, permit):
        if type(permit) is not OneTimePermit:
            return None
        return self._grants.pop(permit, None)

    def clear(self):
        self._grants.clear()
