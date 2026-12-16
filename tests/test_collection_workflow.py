"""Offline checks of the collector workflow's write gate and trigger contract."""
from pathlib import Path
import re

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/ats.yml").read_text()


def test_collection_trigger_and_secret_permissions():
    trigger = WORKFLOW.split("permissions:", 1)[0]
    assert "'tracker/**'" in trigger
    assert "'requirements.txt'" in trigger
    assert "'.github/workflows/ats.yml'" in trigger
    assert "'tests/**'" not in trigger
    assert 'cron: "17 */6 * * *"' in trigger
    assert 'cron: "17 3,9,15,21 * * *"' in trigger
    assert "workflow_dispatch:" in trigger
    assert "permissions:\n  contents: read" in WORKFLOW
    assert "if: github.ref == 'refs/heads/main'" in WORKFLOW
    assert "persist-credentials: false" in WORKFLOW


def test_all_live_secret_steps_require_preflight_and_browser():
    # Steps have a fixed six-space YAML indentation. Restrict inspection to
    # the run job; the reusable mirror job requires the explicit validated checkpoint.
    run_job, mirror = WORKFLOW.split("\n  mirror:", 1)
    steps = re.split(r"(?m)^      - (?:name:|uses:|run:)", run_job)[1:]
    preflight = next(i for i, step in enumerate(steps) if "id: collector_preflight" in step)
    browser = next(i for i, step in enumerate(steps) if "id: browser_setup" in step)
    assert preflight < browser
    assert "python -m pytest -q tests" in steps[preflight]
    assert "secrets." not in steps[preflight]
    assert "secrets." not in steps[browser]
    assert not re.search(r"(?m)^        (?:if|continue-on-error):", steps[preflight])
    assert not re.search(r"(?m)^        (?:if|continue-on-error):", steps[browser])
    assert "continue-on-error:" not in run_job
    live = 0
    for i, step in enumerate(steps):
        if "secrets." not in step:
            continue
        live += 1
        assert i > browser, step
        condition = re.search(r"(?m)^        if: (.+)$", step)
        # GitHub's implicit success() gate applies when no condition exists.
        if condition is None or condition.group(1) == "${{ success() }}":
            continue
        expression = condition.group(1)
        assert "!cancelled()" in expression, step
        assert "steps.collector_preflight.outcome == 'success'" in expression, step
        assert "steps.browser_setup.outcome == 'success'" in expression, step
        assert " || " not in expression.split("&& (", 1)[0], step
    assert live >= 10
    assert "needs: run" in mirror
    mirror, public = mirror.split("\n  public_board:", 1)
    assert "needs.run.outputs.mirror_ready == 'true'" in mirror
    assert "!cancelled()" in mirror
    assert "needs.run.result == 'success' || needs.run.result == 'failure'" in mirror
    assert "github.ref == 'refs/heads/main'" in mirror
    assert "success()" in public
    assert "needs.run.outputs.mirror_ready == 'true'" in public
    assert "vars.PUBLIC_BOARD_LISTINGS_ENABLED == 'true'" in public
    assert "--defer-partial-failure" in run_job
    assert "id: mirror_checkpoint" in run_job
    final = run_job.split("- name: Preserve collector failure status", 1)[1]
    assert "steps.collector.outputs.snapshot_state != 'complete'" in final
    assert "exit 1" in final
