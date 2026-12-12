from dataclasses import dataclass, field


@dataclass(frozen=True)
class Paper:
    key: str
    item_type: str
    title: str
    date_added: str = ""  # ISO 8601, as sent by Zotero
    authors: tuple[str, ...] = ()
    # Only the metadata fields that exist for this item type; "" means missing.
    fields: dict[str, str] = field(default_factory=dict)

    def missing_fields(self) -> list[str]:
        missing = [name for name, value in self.fields.items() if not value]
        return missing if self.authors else ["authors", *missing]
