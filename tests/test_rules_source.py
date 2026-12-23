"""The rules file and the taxonomy are obtained on first use."""

import json
from types import SimpleNamespace

import pytest
import requests

from mtg_variability.rules.source import RulesDownloadError, ensure_rules, ensure_taxonomy


class FakeSession:
    def __init__(self, content=b"", status=200):
        self.content, self.status, self.urls = content, status, []

    def get(self, url, timeout):
        self.urls.append(url)
        response = requests.Response()
        response.status_code, response._content = self.status, self.content
        return response


@pytest.fixture
def config(tmp_path):
    return SimpleNamespace(
        comprehensive_rules_path=tmp_path / "rules" / "MagicCompRules 1.txt",
        taxonomy_path=tmp_path / "rules" / "taxonomy.json",
        rules_url="https://example.org/rules.txt",
    )


def test_rules_are_downloaded_once(config, rules_file):
    session = FakeSession(rules_file.read_bytes())
    path = ensure_rules(config, session)
    assert path.read_bytes() == rules_file.read_bytes()
    ensure_rules(config, session)
    assert session.urls == [config.rules_url]


@pytest.mark.parametrize("session", [FakeSession(b"<html>Not found</html>"), FakeSession(b"", status=404)])
def test_a_failed_download_explains_the_fix_and_leaves_no_file(config, session):
    with pytest.raises(RulesDownloadError, match="config.toml"):
        ensure_rules(config, session)
    assert not config.comprehensive_rules_path.exists()


def test_taxonomy_follows_the_rules_file(config, rules_file):
    session = FakeSession(rules_file.read_bytes())
    path = ensure_taxonomy(config, session)
    assert json.loads(path.read_text(encoding="utf-8"))["metadata"]["source_file"] == "MagicCompRules 1.txt"

    before = path.stat().st_mtime_ns
    ensure_taxonomy(config, session)
    assert path.stat().st_mtime_ns == before                     # nothing to do

    config.comprehensive_rules_path = config.comprehensive_rules_path.with_name("MagicCompRules 2.txt")
    ensure_taxonomy(config, session)
    assert json.loads(path.read_text(encoding="utf-8"))["metadata"]["source_file"] == "MagicCompRules 2.txt"
