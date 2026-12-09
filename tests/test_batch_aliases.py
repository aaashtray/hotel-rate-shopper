from datetime import date
from pathlib import Path

import pytest

from rate_shopper.batch import write_batch
from rate_shopper.domain.capture import BatchConfig, BrowserCapture
from rate_shopper.domain.models import Platform, Scenario

ROOT = Path(__file__).parents[1]


@pytest.mark.parametrize("reviewed", [False, True])
def test_direct_capture_requires_reviewed_canonical_url(tmp_path: Path, reviewed: bool) -> None:
    # Keep the published observed fixture unchanged; only the mapping is synthetic.
    capture = BrowserCapture.model_validate_json(
        (ROOT / "tests/fixtures/observed/ozon-bandos-bank-prices.json").read_bytes()
    )
    config = BatchConfig.model_validate_json((ROOT / "config/hotels.json").read_bytes())
    original = next(h for h in config.hotels if h.id == "geo-0")
    target = original.model_copy(update={
        "urls": {Platform.OZON: "https://www.ozon.ru/travel/hotels/product/synthetic-old-slug/"},
        "verified_url_aliases": {
            Platform.OZON: (capture.requested_url or capture.url,),
        } if reviewed else {},
    })
    scenario = Scenario.model_validate_json((ROOT / "config/scenario.json").read_bytes())
    scenario = scenario.model_copy(update={
        "checkin": date(2026, 12, 4), "checkout": date(2026, 12, 6),
    })
    captures = tmp_path / "captures"
    captures.mkdir()
    (captures / "canonical.json").write_text(capture.model_dump_json())
    config_path, scenario_path = tmp_path / "hotels.json", tmp_path / "scenario.json"
    batch = BatchConfig(hotels=(target,), platforms=(Platform.OZON,))
    config_path.write_text(batch.model_dump_json())
    scenario_path.write_text(scenario.model_dump_json())
    result = write_batch(captures, config_path, scenario_path, tmp_path / "report")
    assert result["metrics"]["captured_observations"] == int(reviewed)
    assert result["observations"][0]["status"] == ("AVAILABLE" if reviewed else "UNKNOWN")
    assert len(result["offers"]) == (2 if reviewed else 0)
