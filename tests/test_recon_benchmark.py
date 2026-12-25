import subprocess
import sys
import uuid

import pytest
from recon import benchmark_recon as benchmark


def test_failed_engine_is_not_reported_as_a_measurement(monkeypatch):
    monkeypatch.setattr(benchmark, "RECON_ENGINE", sys.executable)
    with pytest.raises(subprocess.CalledProcessError):
        benchmark.run_recon("ledger", "bank", str(uuid.uuid4()), ".")


def test_each_run_uses_a_unique_uuid(monkeypatch):
    batches = []
    monkeypatch.setattr(benchmark, "generate_files", lambda *a: ("ledger", "bank", 0))
    def run(ledger, bank, batch, tmp):
        batches.append(uuid.UUID(batch))
        return {"elapsed": 1, "returncode": 0, "stderr": ""}
    monkeypatch.setattr(benchmark, "run_recon", run)
    monkeypatch.setattr("sys.argv", ["benchmark", "--rows", "1", "--runs", "2"])
    benchmark.main()
    assert len(set(batches)) == 2
