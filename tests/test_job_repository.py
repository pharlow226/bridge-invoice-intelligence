import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from unittest.mock import Mock

import pytest

from app.job_repository import InvoiceJobRepository


@pytest.fixture
def repository(tmp_path):
    return InvoiceJobRepository(tmp_path / "jobs.sqlite")


def read_jobs(repository):
    with closing(sqlite3.connect(repository.path)) as connection:
        return connection.execute(
            "SELECT state, extraction_json, request_id, cost_ngn FROM invoice_jobs"
        ).fetchall()


def test_100_concurrent_duplicate_sightings_yield_one_mock_submission(repository):
    submit = Mock(return_value={"total": "10.00"})
    start = Barrier(10)

    def process(number):
        if number < 10:
            start.wait(timeout=10)
        job = repository.discover(f"file-{number % 3}", "1", b"identical PDF")
        owner = "manual" if number == 0 else f"scheduler-{number}"
        fence = repository.claim(job, owner, now=1, lease_seconds=10)
        if fence is not None:
            assert repository.start_submission(job, owner, fence, now=2)
            assert repository.record_extraction(
                job, owner, fence, 3, submit(), request_id="mock-request", cost_ngn="0.12",
            )
        return job

    with ThreadPoolExecutor(max_workers=10) as workers:
        jobs = list(workers.map(process, range(100)))
    assert len(set(jobs)) == 1
    submit.assert_called_once_with()
    assert read_jobs(repository) == [("extracted", '{"total": "10.00"}', "mock-request", "0.12")]


def test_drive_revision_mismatch_and_content_deduplication(repository):
    job = repository.discover("first", "r1", b"old")
    assert repository.discover("renamed", "r2", b"old") == job
    assert repository.discover("first", "r2", b"new") != job
    with pytest.raises(ValueError, match="different content"):
        repository.discover("first", "r1", b"different")


def test_restart_releases_claim_before_submission_and_fences_stale_worker(repository):
    job = repository.discover("file", "1", b"invoice")
    first = repository.claim(job, "old", now=1, lease_seconds=2)
    assert not repository.record_extraction(job, "old", first, 2, {})
    restarted = InvoiceJobRepository(repository.path)
    assert restarted.recover_expired(now=3) == 1
    second = restarted.claim(job, "new", now=3, lease_seconds=5)
    assert second > first
    assert not restarted.start_submission(job, "old", first, now=4)
    assert restarted.start_submission(job, "new", second, now=4)


@pytest.mark.parametrize("reported_timeout", [False, True])
def test_remote_acceptance_then_crash_or_timeout_stays_uncertain(repository, reported_timeout):
    job = repository.discover("file", "1", b"invoice")
    fence = repository.claim(job, "old", now=1, lease_seconds=2)
    assert repository.start_submission(job, "old", fence, now=2)
    accepted_remotely = Mock()
    accepted_remotely()
    if reported_timeout:
        assert repository.quarantine_submission(job, "old", fence)
    restarted = InvoiceJobRepository(repository.path)
    assert restarted.recover_expired(now=3) == (0 if reported_timeout else 1)
    assert restarted.claim(job, "retry", now=4, lease_seconds=5) is None
    assert not restarted.record_extraction(job, "old", fence, 4, {"total": "10.00"})
    assert read_jobs(restarted) == [("uncertain", None, None, None)]
    accepted_remotely.assert_called_once_with()


def test_replayed_result_and_drive_move_retry_do_not_repeat_inference(repository):
    job = repository.discover("file", "1", b"invoice")
    fence = repository.claim(job, "worker", now=1, lease_seconds=10)
    assert repository.start_submission(job, "worker", fence, now=2)
    assert repository.record_extraction(job, "worker", fence, 3, {"tax": None})
    assert not repository.record_extraction(job, "worker", fence, 4, {"tax": "99.00"})
    move = Mock(side_effect=[TimeoutError, None])
    with pytest.raises(TimeoutError):
        move()
    restarted = InvoiceJobRepository(repository.path)
    assert read_jobs(restarted) == [("extracted", '{"tax": null}', None, None)]
    assert restarted.claim(job, "retry", now=5, lease_seconds=5) is None
    move()
    assert restarted.mark_routed(job)
    assert not restarted.mark_routed(job)
