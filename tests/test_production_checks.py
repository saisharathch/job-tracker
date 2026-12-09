from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch
from scripts import production_checks as checks


def test_recent_mirror_must_have_successful_import():
    current = datetime.now(timezone.utc).isoformat()
    runs = {"workflow_runs": [{"updated_at": current, "id": 1}]}
    for conclusion, expected in [("skipped", False), ("success", True)]:
        jobs = {"jobs": [{"conclusion": "success", "steps": [
            {"name": "Import and validate Sheets snapshots", "conclusion": conclusion}]}]}
        with patch.object(checks, "read", side_effect=[
            (200, "json", json.dumps(runs).encode()), (200, "json", json.dumps(jobs).encode())]):
            assert checks.collector_fresh("fixture") is expected
    old = (datetime.now(timezone.utc) - timedelta(hours=9)).isoformat()
    with patch.object(checks, "read", return_value=(200, "json", json.dumps({"workflow_runs":[{"updated_at":old,"id":1}]}).encode())):
        assert not checks.collector_fresh("fixture")


def test_public_health_rejects_html_and_private_success():
    with patch.object(checks, "read", return_value=(200, "text/html", b"starting")):
        assert not checks.health()
    with patch.object(checks, "read", return_value=(200, "application/json", b'{"rows":[]}')):
        assert not checks.private_gate()
    with patch.object(checks, "read", return_value=(401, "application/json", b"")):
        assert checks.private_gate()
