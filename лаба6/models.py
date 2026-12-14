"""Поля записи отгрузки и справочники, загружаемые из dicts.json.

Справочники — обычные словари-множества в памяти (DICTS), но живут в данных,
а не в коде: пополнение через add_reference() пишет на диск и сразу меняет
проверку в make_shipment, перезапуск не нужен.
"""

from datetime import datetime
import json
import math
import os

FIELDS = ("id", "date", "product", "volume", "destination", "transport", "status")
DICT_PATH = "dicts.json"
DATE_FMT = "%Y-%m-%d"

_DEFAULTS = {
    "products": [
        "АИ-92", "АИ-95", "АИ-100", "ДТ", "мазут М-100",
        "бензин-растворитель", "СУГ",
    ],
    "statuses": ["план", "погрузка", "в пути", "доставлено", "отменено"],
    "transports": ["жд", "авто", "труба", "вода"],
}


def _load_dicts():
    if not os.path.exists(DICT_PATH):
        return {k: set(v) for k, v in _DEFAULTS.items()}
    with open(DICT_PATH, encoding="utf-8") as fh:
        raw = json.load(fh)
    return {k: set(v) for k, v in raw.items()}


DICTS = _load_dicts()          # {"products": set(...), ...} — пополняемые словари
PRODUCTS = DICTS["products"]   # ссылки на множества внутри DICTS (не копии)
STATUSES = DICTS["statuses"]
TRANSPORT = DICTS["transports"]


def _save_dicts():
    with open(DICT_PATH, "w", encoding="utf-8") as fh:
        json.dump(
            {k: sorted(v) for k, v in DICTS.items()},
            fh,
            ensure_ascii=False,
            indent=2,
        )


def add_reference(name, value):
    """Пополнение справочника: значение в множество + сохранение на диск.
    Возвращает True, если значение действительно новое."""
    if name not in DICTS:
        raise KeyError(f"нет такого справочника: {name!r}")
    clean_val = value.strip() if isinstance(value, str) else ""
    if not clean_val:
        raise ValueError("значение справочника не может быть пустым")
    if clean_val in DICTS[name]:
        return False
    DICTS[name].add(clean_val)
    _save_dicts()
    return True


def remove_reference(name, value):
    """Слой справочника: убирает значение из DICTS и пишет dicts.json.
    Ссылки записей НЕ трогает — это слой индексов (Registry.remove_reference)."""
    if name not in DICTS:
        raise KeyError(f"нет такого справочника: {name!r}")
    if value not in DICTS[name]:
        return False
    DICTS[name].discard(value)
    _save_dicts()
    return True


def make_shipment(shipment_id, date, product, volume, destination,
                  transport, status):
    """Создаёт запись-dict и проверяет значения по пополняемым справочникам."""
    if not isinstance(date, str):
        raise ValueError("дата должна быть строкой ГГГГ-ММ-ДД")
    try:
        datetime.strptime(date, DATE_FMT)
    except ValueError as exc:
        raise ValueError(f"некорректная дата (ожидается ГГГГ-ММ-ДД): {date!r}") from exc

    if product not in PRODUCTS:
        raise ValueError(f"нефтепродукт не из справочника: {product!r}")
    if status not in STATUSES:
        raise ValueError(f"статус не из справочника: {status!r}")
    if transport not in TRANSPORT:
        raise ValueError(f"транспорт не из справочника: {transport!r}")
    if not math.isfinite(volume) or not (0 < volume <= 100_000):
        raise ValueError(f"объём вне диапазона (0; 100000]: {volume}")

    clean_dest = destination.strip() if isinstance(destination, str) else ""
    if not clean_dest:
        raise ValueError("пункт назначения не может быть пустым")

    return {
        "id": int(shipment_id),
        "date": date,
        "product": product,
        "volume": float(volume),
        "destination": clean_dest,
        "transport": transport,
        "status": status,
    }

