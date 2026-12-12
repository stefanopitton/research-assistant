from dataclasses import dataclass


@dataclass(frozen=True)
class Paper:
    key: str
    item_type: str
    title: str
