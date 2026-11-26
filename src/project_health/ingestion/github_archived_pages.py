"""Replay bounded, locally checked GitHub responses through the regular pager."""
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
import json

from project_health.ingestion.github_client import GitHubClient
from project_health.ingestion.github_page_checkpoint import _unique


_MAX_PAGE_BYTES = 16 * 1024 * 1024


class ArchivedGithubPageClient(GitHubClient):
    def __init__(self, read_page, directory, digests, *, prefix="", require_date=False):
        super().__init__()
        self.read_page = read_page
        self.directory = Path(directory)
        self.prefix = prefix
        self.digests = iter(digests)
        self.page = 0
        self.require_date = require_date
        self.last_response_at = None

    def _request_json(self, url, *, opener=None):
        digest = next(self.digests, None)
        if digest is None:
            raise ValueError("archived GitHub page chain did not end")
        self.page += 1
        filename = self.directory / f"{self.prefix}{self.page:04d}.json"
        body = self.read_page(filename, _MAX_PAGE_BYTES, digest)
        archive = json.loads(body.decode("utf-8"), object_pairs_hook=_unique)
        expected_headers = {"Date", "Link"} if self.require_date else {"Link"}
        if (not isinstance(archive, dict) or set(archive) != {"url", "payload", "headers"} or archive["url"] != url
                or not isinstance(archive["headers"], dict) or set(archive["headers"]) != expected_headers
                or any(not isinstance(value, str) for value in archive["headers"].values())
                or not isinstance(archive["payload"], list) or len(archive["payload"]) > 100):
            raise ValueError("invalid archived GitHub page")
        if self.require_date:
            stamp = archive["headers"]["Date"]
            moment = parsedate_to_datetime(stamp)
            if (format_datetime(moment, usegmt=True) != stamp
                    or (self.last_response_at is not None and moment < self.last_response_at)):
                raise ValueError("invalid archived GitHub response date")
            self.last_response_at = moment
        link = archive["headers"]["Link"]
        headers = {"Link": link} if link else {}
        return archive["payload"], headers
