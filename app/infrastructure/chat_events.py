from asyncio import Event
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field


@dataclass(eq=False, slots=True)
class ChatSubscription:
    wake: Event = field(default_factory=Event)
    changed: bool = False

    def take_change(self) -> bool:
        self.wake.clear()
        changed, self.changed = self.changed, False
        return changed


class ChatEvents:
    """One pending invalidation per connected client, within a single process."""

    def __init__(self) -> None:
        self._subscriptions: set[ChatSubscription] = set()

    @contextmanager
    def subscribe(self) -> Iterator[ChatSubscription]:
        listener = ChatSubscription()
        self._subscriptions.add(listener)
        try:
            yield listener
        finally:
            self._subscriptions.remove(listener)

    def publish(self) -> None:
        for listener in self._subscriptions:
            listener.changed = True
            listener.wake.set()

    def revalidate_sessions(self) -> None:
        for listener in self._subscriptions:
            listener.wake.set()
