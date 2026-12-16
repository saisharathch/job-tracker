from datetime import datetime, timedelta, timezone
import json
from unittest.mock import patch
from scripts import production_checks as checks


def response(value):
    return 200, "json", json.dumps(value).encode()


def run(run_id=1, conclusion="success", age=0, branch="main"):
    stamp = (datetime.now(timezone.utc) - timedelta(hours=age)).isoformat()
    return {"id": run_id, "head_branch": branch, "status": "completed",
            "path": ".github/workflows/ats.yml", "conclusion": conclusion,
            "created_at": stamp, "updated_at": stamp}


def jobs(conclusion="success"):
    return {"jobs": [{"conclusion": "success", "steps": [
        {"name": "Import and validate Sheets snapshots", "conclusion": conclusion}]}]}


def test_recent_mirror_must_have_successful_import():
    for conclusion, expected in [("skipped", False), ("success", True)]:
        with patch.object(checks, "read", side_effect=[
            response({"workflow_runs": [run()]}), response(jobs(conclusion))]):
            assert checks.collector_status("fixture") == (True, expected)
    for age in [9, -1]:
        with patch.object(checks, "read", return_value=response({"workflow_runs": [run(age=age)]})) as read:
            assert checks.collector_status("fixture") == (True, False)
            assert read.call_count == 1


def test_latest_failure_cannot_be_hidden_by_older_success():
    with patch.object(checks, "read", side_effect=[
        response({"workflow_runs": [run(2, "failure"), run(1, age=3)]}),
        response(jobs("skipped")), response(jobs())]) as read:
        assert checks.collector_status("fixture") == (False, True)
        assert "branch=main&status=completed" in read.call_args_list[0].args[0]
        assert "/actions/runs/2/jobs" in read.call_args_list[1].args[0]
        assert "/actions/runs/1/jobs" in read.call_args_list[2].args[0]


def test_event_checks_exact_run_and_never_uses_previous_success():
    with patch.object(checks, "read", side_effect=[response(run(2, "failure")), response(jobs("skipped"))]) as read:
        assert checks.collector_status("fixture", "2") == (False, False)
        assert read.call_count == 2
        assert read.call_args_list[0].args[0].endswith("/actions/runs/2")
        assert read.call_args_list[1].args[0].endswith("/actions/runs/2/jobs")
    with patch.object(checks, "read", side_effect=[response(run(2, "failure")), response(jobs())]):
        assert checks.collector_status("fixture", "2") == (False, True)
    with patch.object(checks, "read", side_effect=[response(run(2)), response(jobs())]):
        assert checks.collector_status("fixture", "2") == (True, True)


def test_rerun_timestamp_does_not_make_old_import_fresh():
    record = run()
    record["created_at"] = run(age=10)["created_at"]
    with patch.object(checks, "read", side_effect=[response(record), response(jobs())]):
        assert checks.collector_status("fixture", "1") == (True, False)
    evidence = jobs()
    evidence["jobs"][0]["steps"][0]["completed_at"] = run(age=1)["updated_at"]
    with patch.object(checks, "read", side_effect=[response(record), response(evidence)]):
        assert checks.collector_status("fixture", "1") == (True, True)


def test_non_main_and_missing_token_fail_closed():
    with patch.object(checks, "read", return_value=response(run(branch="preview"))) as read:
        assert checks.collector_status("fixture", "1") == (False, False)
        assert checks.collector_status(None) == (False, False)
        assert read.call_count == 1


def test_collection_only_does_not_probe_public_site():
    with patch.dict(checks.os.environ, {"CHECK_PUBLIC": "false", "CHECK_COLLECTION": "true"}, clear=True):
        with patch.object(checks, "collector_status", return_value=(True, True)), patch.object(checks, "check") as public:
            checks.main()
            public.assert_not_called()


def test_public_health_rejects_html_and_private_success():
    with patch.object(checks, "read", return_value=(200, "text/html", b"starting")):
        assert not checks.health()
    with patch.object(checks, "read", return_value=(200, "application/json", b'{"rows":[]}')):
        assert not checks.private_gate()
    with patch.object(checks, "read", return_value=(401, "application/json", b"")):
        assert checks.private_gate()
