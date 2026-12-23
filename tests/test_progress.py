"""Progress shown in the messages of every phase."""

import logging
from types import SimpleNamespace

from mtg_variability.extraction.scryfall.client import ScryfallClient
from mtg_variability.extraction.scryfall.options import ScryfallOptions
from mtg_variability.utils.progress import progress, tracked


def test_percentage_only_reaches_100_at_the_end():
    assert progress(21, 144) == "(21/144, 14%)"
    assert progress(999, 1000) == "(999/1000, 99%)"
    assert progress(1000, 1000) == "(1000/1000, 100%)"
    assert progress(0, 0) == "(0/0, 100%)"


def test_tracked_yields_everything_and_reports_by_steps():
    messages = []
    assert list(tracked(range(250), "cards", messages.append)) == list(range(250))
    assert len(messages) == 10
    assert messages[0] == "(25/250, 10%) cards" and messages[-1] == "(250/250, 100%) cards"


def test_tracked_reports_an_item_after_it_is_processed():
    events = []
    for item in tracked(["a", "b"], "done", events.append):
        events.append(item)
    assert events == ["a", "(1/2, 50%) done", "b", "(2/2, 100%) done"]


def test_tracked_without_items_is_silent():
    messages = []
    assert list(tracked([], "nothing", messages.append)) == [] and messages == []


def test_bulk_download_reports_the_bytes_received(tmp_path, caplog):
    size = 1 << 20

    class Raw:
        received = 0

        def tell(self):
            return self.received

    def chunks(chunk_size):
        for _ in range(4):
            raw.received += size
            yield b"x"

    raw = Raw()
    response = SimpleNamespace(status_code=200, headers={"Content-Length": str(4 * size)}, iter_content=chunks, raw=raw)
    session = SimpleNamespace(headers={}, get=lambda *args, **kwargs: response)
    with caplog.at_level(logging.INFO):
        path = ScryfallClient(ScryfallOptions(), session=session).download("https://x/bulk", tmp_path / "bulk")
    assert path.read_bytes() == b"xxxx"
    assert [r.message for r in caplog.records][:2] == ["Downloading: 1 of 4 MB (25%)", "Downloading: 2 of 4 MB (50%)"]
    assert caplog.records[-1].message == "Downloading: 4 of 4 MB (100%)"
