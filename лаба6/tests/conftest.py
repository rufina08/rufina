import pytest
import models
from models import make_shipment
from storage import Registry


@pytest.fixture
def reg(tmp_path, monkeypatch):
    """Изолированный реестр и справочники во временной директории."""
    dict_file = tmp_path / "dicts.json"
    monkeypatch.setattr(models, "DICT_PATH", str(dict_file))

    fresh_dicts = {k: set(v) for k, v in models._DEFAULTS.items()}
    models.DICTS.clear()
    models.DICTS.update(fresh_dicts)
    monkeypatch.setattr(models, "PRODUCTS", models.DICTS["products"])
    monkeypatch.setattr(models, "STATUSES", models.DICTS["statuses"])
    monkeypatch.setattr(models, "TRANSPORT", models.DICTS["transports"])

    ship_file = tmp_path / "shipments_test.json"
    registry = Registry(str(ship_file))

    demo = [
        ("2026-10-05", "АИ-92", 2400, "НПЗ Омск", "жд", "доставлено"),
        ("2026-11-02", "ДТ", 5100, "Станция Войновка", "жд", "в пути"),
        ("2026-11-18", "АИ-95", 1800, "НПЗ Омск", "авто", "погрузка"),
        ("2026-11-20", "мазут М-100", 7300, "Порт Приморск", "вода", "план"),
        ("2026-11-25", "СУГ", 900, "ГНС Челябинск", "авто", "план"),
    ]
    for date, product, volume, dest, transport, status in demo:
        registry.add(
            make_shipment(
                registry.next_id(), date, product, volume, dest, transport, status
            )
        )

    return registry
