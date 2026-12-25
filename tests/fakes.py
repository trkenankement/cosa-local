"""Stand-in for EntryRuntime with the same shared fields and nothing else."""

from custom_components.cosa_local.shared_state import SharedState


class FakeRuntime(SharedState):
    def __init__(self, **fields):
        self.__dict__.update(fields)

    def snapshot(self):
        return None

    def device_clock(self):
        return None, None

    def refresh(self):
        pass
