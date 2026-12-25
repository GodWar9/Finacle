# Local performance measurements

Run on 2026-12-25 against an isolated Docker Desktop Compose project at
`e4e6ec3` plus this report. Ports were remapped to loopback to avoid an
existing Redis port. Synthetic credentials and accounts were used.

## Environment

- Windows 11 Home, version 10.0.26300
- Intel Core i9-13900HX, 24 cores, 32 logical processors
- Host RAM 16,849,256,448 bytes
- Docker Desktop reported 32 CPUs and 8,157,618,176 bytes of memory

## Gateway load

One run of `run_load_test` with 50 requests and concurrency 50, using
distinct idempotency keys against the same account pair.

| Measurement | Result |
| --- | ---: |
| Successful | 22 |
| HTTP 503 | 28 |
| HTTP 502 | 0 |
| Duration | 0.41 s |
| Throughput, including failures | 121.00 requests/s |
| Successful request median | 328.25 ms |
| Successful request p95 | 387.36 ms |
| Successful request p99 | 399.18 ms |

The no-502 target was met in this run. The 503 responses indicate exhausted
serialization retries. This single run does not establish sustained throughput.

## Reconciliation

Generated 1,000,000 ledger rows with the benchmark generator and a requested
2% exception injection rate. The engine ran in a container with
`OMP_NUM_THREADS=4` and wrote results to the isolated PostgreSQL instance.

| Measurement | Result |
| --- | ---: |
| Bank rows parsed | 993,323 |
| Exceptions reported | 26,713 |
| Matcher time | 4,722 ms |
| Container invocation wall time | 15.919 s |
| Input generation time | 3.470 s |
| Exit code | 0 |

Wall time includes container startup, parsing, matching and database writes.
Generation time is separate. The random generator was not seeded, so a
repeat can produce a different exception count.
