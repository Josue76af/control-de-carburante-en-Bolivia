from datetime import datetime, timezone
from zoneinfo import ZoneInfo


BOLIVIA = ZoneInfo("America/La_Paz")


def hora_boliviana(value: datetime | str) -> str:
    if isinstance(value, str):
        value = datetime.fromisoformat(value)
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(BOLIVIA).strftime("%d/%m/%Y %H:%M:%S")
