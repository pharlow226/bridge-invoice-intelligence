# Concurrency verification report

The initial audit found mocked Bridge and Drive adapters, a local one-call smoke guard, and sequential Drive move detection. It found no durable invoice job state machine or scheduler. The previous 55 tests did not measure end-to-end concurrency.

The local SQLite repository now enforces unique Drive observations and content hashes, enables WAL and a five-second busy timeout, and gives one worker an atomic claim with a lease and fence. The repository is used only by local tests at this stage. The application startup, Drive adapter and Bridge adapters do not invoke it.

`python -m pytest -q` with `PYTHONPATH` pointed to the local evaluation dependencies reported **61 passed in 3.37s**. A test ran 100 duplicate observations across ten threads, including simulated manual and scheduler callers and different file IDs. It recorded one canonical job, one mocked inference submission and one stored extraction. The suite also tested exact-byte deduplication, revision conflicts, and fenced recovery with an expired lease.

Pending verification includes actual scheduler and manual entry points, explicit lock exhaustion, bounded scheduler concurrency and backpressure, supplier and invoice-number duplicate detection, and financial-record uniqueness. The test observed zero duplicate job records and zero duplicate inference submissions in its controlled scenario. There was no live request or financial-record test.
