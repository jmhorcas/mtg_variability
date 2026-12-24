"""Bulk streaming, adapters and the whole Phase 1 pipeline (no network)."""

import csv
import gzip
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import scryfall_fixtures as F  # noqa: E402

from mtg_variability.extraction.persistence.csv_repository import CSVRepository  # noqa: E402
from mtg_variability.extraction.pipeline import DownloadPipeline  # noqa: E402
from mtg_variability.extraction.scryfall.adapters import (  # noqa: E402
    StoredBulkAdapter,
    ScryfallApiAdapter, ScryfallBulkAdapter,
)
from mtg_variability.extraction.scryfall.bulk import (  # noqa: E402
    BulkStore, download_url, find_bulk_entry, iter_cards, iter_json_array,
)
from mtg_variability.extraction.scryfall.client import API, ScryfallError, ScryfallNotFound  # noqa: E402
from mtg_variability.extraction.scryfall.options import ScryfallOptions  # noqa: E402

ALL_CARDS = [F.SERRA_ANGEL, F.PLAINS, F.FIRE_ICE, F.DELVER, F.TOKEN, F.ART, F.DIGITAL, F.JACE]


class FakeClient:
    """Stands in for ScryfallClient: serves /sets, /bulk-data, searches and downloads."""

    def __init__(self, bulk_file: Path | None = None, search=None):
        self.bulk_file, self.search, self.downloads = bulk_file, search or {}, 0

    def get(self, url, params=None):
        if url.endswith("/sets"):
            return {"data": F.SETS}
        if url.endswith("/bulk-data/default_cards"):
            return {"type": "default_cards", "download_uri": "https://data.scryfall.io/x.json", "updated_at": "now"}
        if url.endswith("/bulk-data"):
            return {"data": [{"type": "default_cards", "updated_at": "now", "uri": f"{API}/bulk-data/abc"}]}
        raise AssertionError(url)

    def paginate(self, url, params=None):
        code = params["q"].split(":")[1]
        if code not in self.search:
            raise ScryfallNotFound(404, "none")
        yield from self.search[code]

    def download(self, url, destination):
        self.downloads += 1
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(self.bulk_file.read_bytes())
        return destination


@pytest.fixture
def bulk_file(tmp_path):
    path = tmp_path / "source.json"
    path.write_text(json.dumps(ALL_CARDS, indent=1), encoding="utf-8")
    return path


def options(tmp_path, **kw):
    return ScryfallOptions(cache_dir=tmp_path / "cache", **kw)


@pytest.mark.parametrize("chunk", [5, 64, 1 << 20])
def test_json_array_streaming_survives_any_chunk_boundary(bulk_file, chunk):
    assert list(iter_json_array(bulk_file, chunk_size=chunk)) == ALL_CARDS


def test_bulk_is_downloaded_once_and_split_by_set(tmp_path, bulk_file):
    client = FakeClient(bulk_file)
    store = BulkStore(options(tmp_path), client)

    store.ensure()
    store.ensure()                                   # fresh cache: no second download

    assert client.downloads == 1
    assert sorted(p.stem for p in store.sets_dir.glob("*.jsonl")) == [
        "APC", "AUNK", "ISD", "LEA", "LRW", "TLEA", "YMID",
    ]
    assert [c["name"] for c in store.read_set("lea")] == ["Serra Angel", "Plains"]
    assert list(store.read_set("zzz")) == []


def test_bulk_adapter_filters_orders_and_maps(tmp_path, bulk_file):
    adapter = ScryfallBulkAdapter(options(tmp_path), FakeClient(bulk_file))

    names = [c.attributes["name"] for c in adapter.get_cards("LEA")]

    assert names == ["Serra Angel", "Plains"]                # collector order 40, 294
    assert adapter.get_cards("TLEA") == []                   # tokens are not game cards
    assert [c.attributes["name"] for c in adapter.get_cards("YMID")] == ["A-Serra Angel"]
    first = adapter.get_cards("LEA")[0]
    assert first.id == "id-serra" and first.multiverse_id == 123 and first.number == "40"


def test_catalog_is_chronological_and_filtered(tmp_path, bulk_file):
    adapter = ScryfallBulkAdapter(options(tmp_path), FakeClient(bulk_file))

    codes = [e.code for e in adapter.get_expansions()]

    assert codes == ["LEA", "LEB", "UNH", "YMID"]            # token and memorabilia sets removed
    limited = ScryfallBulkAdapter(options(tmp_path, limit_sets=2), FakeClient(bulk_file)).get_expansions()
    assert [e.code for e in limited] == ["LEA", "LEB"]
    only = ScryfallBulkAdapter(options(tmp_path, only_sets=("unh",)), FakeClient(bulk_file)).get_expansions()
    assert [e.code for e in only] == ["UNH"]
    no_digital = ScryfallBulkAdapter(options(tmp_path, include_digital=False), FakeClient(bulk_file)).get_expansions()
    assert "YMID" not in [e.code for e in no_digital]


def test_api_adapter_asks_for_every_print_and_tolerates_empty_sets(tmp_path):
    seen = {}

    class Spy(FakeClient):
        def paginate(self, url, params=None):
            seen.update(params)
            return super().paginate(url, params)

    adapter = ScryfallApiAdapter(options(tmp_path), Spy(search={"lea": [F.PLAINS, F.SERRA_ANGEL, F.SERRA_ANGEL]}))

    cards = adapter.get_cards("LEA")

    assert seen["unique"] == "prints" and seen["include_variations"] == "true" and seen["q"] == "e:lea"
    assert [c.attributes["name"] for c in cards] == ["Serra Angel", "Plains"]   # sorted, deduplicated
    assert adapter.get_cards("NONE") == []


def test_pipeline_writes_indexed_csvs_with_the_phase2_columns(tmp_path, bulk_file):
    repository = CSVRepository(products_dir=tmp_path / "cards", expansions_file=tmp_path / "exp" / "all_expansions.csv")
    adapter = ScryfallBulkAdapter(options(tmp_path), FakeClient(bulk_file))

    result = DownloadPipeline(provider=adapter, repository=repository).run()

    assert result.successful and result.downloaded == 4
    files = sorted(p.name for p in (tmp_path / "cards").glob("*.csv"))
    assert files[0].startswith("0001-LEA-") and files[1].startswith("0002-LEB-")
    rows = list(csv.DictReader((tmp_path / "cards" / files[0]).open(encoding="utf-8", newline="")))
    assert {"name", "type", "text", "cmc", "mana_cost", "colors", "oracle_id"} <= set(rows[0])
    catalog = list(csv.DictReader((tmp_path / "exp" / "all_expansions.csv").open(encoding="utf-8", newline="")))
    assert [r["code"] for r in catalog] == ["LEA", "LEB", "UNH", "YMID"] and catalog[0]["type"] == "core"
    # a second run skips what exists; --refresh (force) downloads again
    assert DownloadPipeline(provider=adapter, repository=repository).run().skipped == 4
    assert DownloadPipeline(provider=adapter, repository=repository, force=True).run().downloaded == 4


def test_rebuild_writes_the_same_files_without_the_network(tmp_path, bulk_file):
    class Offline(FakeClient):
        def get(self, url, params=None):
            raise AssertionError("network")

    catalog, folder = tmp_path / "all_expansions.csv", tmp_path / "cards"
    repository = CSVRepository(products_dir=folder, expansions_file=catalog)
    stored = StoredBulkAdapter(options(tmp_path), catalog)
    stored._client = stored._store._client = Offline()
    with pytest.raises(FileNotFoundError):
        stored.get_expansions()

    DownloadPipeline(ScryfallBulkAdapter(options(tmp_path), FakeClient(bulk_file)), repository).run()
    before = {p: p.read_bytes() for p in [catalog, *folder.iterdir()]}
    assert DownloadPipeline(stored, repository, force=True).run().downloaded == 4
    assert {p: p.read_bytes() for p in [catalog, *folder.iterdir()]} == before


class BulkApi:
    """Programmable /bulk-data responses."""

    def __init__(self, single=None, listing=None, by_uri=None):
        self.single, self.listing, self.by_uri = single, listing, by_uri or {}

    def get(self, url, params=None):
        if url.endswith("/bulk-data/default_cards"):
            if self.single is None:
                raise ScryfallNotFound(404, "nope")
            return self.single
        if url.endswith("/bulk-data"):
            return {"data": self.listing or []}
        return self.by_uri[url]


def test_bulk_entry_is_read_from_the_single_object_endpoint_first():
    entry = find_bulk_entry(BulkApi(single={"type": "default_cards", "download_uri": "https://x/y.json"}), "default_cards")

    assert entry["download_uri"] == "https://x/y.json"


def test_bulk_entry_falls_back_to_the_list_and_to_the_objects_own_uri():
    in_list = BulkApi(listing=[{"type": "default_cards", "download_uri": "https://x/list.json"}])
    assert find_bulk_entry(in_list, "default_cards")["download_uri"] == "https://x/list.json"

    via_uri = BulkApi(
        listing=[{"type": "default_cards", "uri": f"{API}/bulk-data/abc"}],
        by_uri={f"{API}/bulk-data/abc": {"type": "default_cards", "download_uri": "https://x/uri.json"}},
    )
    assert find_bulk_entry(via_uri, "default_cards")["download_uri"] == "https://x/uri.json"


def test_missing_download_uri_gives_a_diagnosable_error_not_a_keyerror():
    api = BulkApi(single={"type": "default_cards", "updated_at": "now"}, listing=[{"type": "default_cards", "id": "1"}])

    with pytest.raises(ScryfallError) as error:
        find_bulk_entry(api, "default_cards")

    assert "download_uri" in str(error.value) and "updated_at" in str(error.value)


def test_bulk_problems_stop_the_run_once_before_the_set_loop(tmp_path):
    class Broken(FakeClient):
        def get(self, url, params=None):
            if "/bulk-data" in url:
                return {"type": "default_cards"}           # no download_uri anywhere
            return super().get(url, params)

    adapter = ScryfallBulkAdapter(options(tmp_path), Broken())

    with pytest.raises(ScryfallError):
        adapter.get_expansions()                         # fails here, not once per set


# --- the real response of /bulk-data/default_cards seen in December 2026 ---------
REAL_ENTRY = {
    "object": "bulk_data", "id": "abc", "type": "default_cards", "updated_at": "2026-12-03T10:06:53.500+00:00",
    "uri": f"{API}/bulk-data/abc", "name": "Default Cards", "description": "...", "compressed_size": 1,
    "jsonl_download_uri": "https://data.scryfall.io/default-cards/default-cards.jsonl",
}


def test_entry_with_only_jsonl_download_uri_is_accepted():
    api = BulkApi(single=REAL_ENTRY)

    entry = find_bulk_entry(api, "default_cards")

    assert download_url(entry).endswith(".jsonl")


def test_both_links_present_prefers_jsonl():
    assert download_url({"download_uri": "a.json", "jsonl_download_uri": "b.jsonl"}) == "b.jsonl"
    assert download_url({"download_uri": "a.json"}) == "a.json"


@pytest.fixture
def jsonl_file(tmp_path):
    path = tmp_path / "source.jsonl"
    path.write_text("\n".join(json.dumps(c) for c in ALL_CARDS) + "\n", encoding="utf-8")
    return path


def test_cards_are_read_from_jsonl_json_array_and_gzip(tmp_path, bulk_file, jsonl_file):
    gz = tmp_path / "source.jsonl.gz"
    gz.write_bytes(gzip.compress(jsonl_file.read_bytes()))

    assert list(iter_cards(jsonl_file)) == ALL_CARDS
    assert list(iter_cards(bulk_file)) == ALL_CARDS            # old array format
    assert list(iter_cards(gz)) == ALL_CARDS                   # compressed JSON Lines


def test_bulk_store_works_with_the_jsonl_response(tmp_path, jsonl_file):
    class JsonlClient(FakeClient):
        def get(self, url, params=None):
            if url.endswith("/bulk-data/default_cards"):
                return REAL_ENTRY
            return super().get(url, params)

    client = JsonlClient(jsonl_file)
    adapter = ScryfallBulkAdapter(options(tmp_path), client)

    assert [e.code for e in adapter.get_expansions()] == ["LEA", "LEB", "UNH", "YMID"]
    assert [c.attributes["name"] for c in adapter.get_cards("LEA")] == ["Serra Angel", "Plains"]
    assert client.downloads == 1
