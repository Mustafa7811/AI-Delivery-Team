"""The coordinator: moves work through the team, one stage at a time.

After every stage the run stops and waits for a human. The human can:
- approve the work (optionally after editing it), which starts the next agent
- reject it with feedback, which makes the same agent try again (up to 3 attempts)
- stop the run

Nothing moves forward without a human decision, and every step is written
to the audit log.
"""

import json

from . import db, guardrails
from .agent import AgentError, run_agent
from .config import get_agent, get_team
from .quality import run_checks
from .schema import validate

MAX_ATTEMPTS = 3


class WorkflowError(Exception):
    """A problem the user can fix, shown to them as an error message."""


def audit(run_id, actor, action, detail=""):
    db.execute(
        "INSERT INTO audit_log (run_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
        (run_id, actor, action, detail, db.now()),
    )


def set_run(run_id, **fields):
    fields["updated_at"] = db.now()
    columns = ", ".join(f"{key} = ?" for key in fields)
    db.execute(f"UPDATE runs SET {columns} WHERE id = ?", (*fields.values(), run_id))


def get_run(run_id):
    run = db.fetch_one("SELECT * FROM runs WHERE id = ?", (run_id,))
    if not run:
        raise WorkflowError("That run does not exist.")
    return run


def list_runs():
    return db.fetch_all("SELECT * FROM runs ORDER BY id DESC")


def stage_outputs(run_id):
    return db.fetch_all(
        "SELECT * FROM stage_outputs WHERE run_id = ? ORDER BY stage_index, attempt", (run_id,)
    )


def audit_log(run_id):
    return db.fetch_all("SELECT * FROM audit_log WHERE run_id = ? ORDER BY id", (run_id,))


def approved_outputs(run_id, before_stage):
    rows = db.fetch_all(
        "SELECT * FROM stage_outputs WHERE run_id = ? AND status = 'approved' AND stage_index < ? "
        "ORDER BY stage_index",
        (run_id, before_stage),
    )
    return rows


def current_output(run_id):
    run = get_run(run_id)
    return db.fetch_one(
        "SELECT * FROM stage_outputs WHERE run_id = ? AND stage_index = ? ORDER BY attempt DESC LIMIT 1",
        (run_id, run["current_stage"]),
    )


def start_run(team_id, title, brief):
    team = get_team(team_id)
    brief, problems, warnings = guardrails.check_input(brief)
    title = (title or "").strip()[:120]
    if not title:
        problems.insert(0, "Enter a title for this run.")
    if problems:
        raise WorkflowError(" ".join(problems))

    run_id = db.execute(
        "INSERT INTO runs (team_id, title, brief, status, current_stage, warnings, created_at, updated_at) "
        "VALUES (?, ?, ?, 'working', 0, ?, ?, ?)",
        (team_id, title, brief, db.dumps(warnings), db.now(), db.now()),
    )
    audit(run_id, "human", "Started run", f"Team: {team['name']}")
    for warning in warnings:
        audit(run_id, "system", "Flagged input", warning)
    execute_stage(run_id, 0)
    return run_id


def execute_stage(run_id, stage_index, feedback=None, previous_attempt=None):
    run = get_run(run_id)
    team = get_team(run["team_id"])
    agent = get_agent(team["stages"][stage_index])
    attempt = 1 + len(
        db.fetch_all(
            "SELECT id FROM stage_outputs WHERE run_id = ? AND stage_index = ?", (run_id, stage_index)
        )
    )
    set_run(run_id, status="working", current_stage=stage_index)

    earlier = approved_outputs(run_id, stage_index)
    previous = [{"agent_name": get_agent(r["agent_id"])["name"], "output": r["output"]} for r in earlier]
    previous_by_agent = {r["agent_id"]: r["output"] for r in earlier}

    try:
        result = run_agent(agent, run["brief"], previous, feedback, previous_attempt)
    except AgentError as error:
        _record_failure(run_id, stage_index, agent, attempt, str(error))
        return
    except Exception as error:  # API errors, network problems, bad keys
        _record_failure(run_id, stage_index, agent, attempt, f"{type(error).__name__}: {error}")
        return

    quality = run_checks(agent, result.output, previous_by_agent)
    db.execute(
        "INSERT INTO stage_outputs (run_id, stage_index, agent_id, attempt, status, output, quality, "
        "tool_calls, input_tokens, output_tokens, created_at) "
        "VALUES (?, ?, ?, ?, 'awaiting_review', ?, ?, ?, ?, ?, ?)",
        (
            run_id, stage_index, agent["id"], attempt, db.dumps(result.output), db.dumps(quality),
            db.dumps(result.tool_calls), result.input_tokens, result.output_tokens, db.now(),
        ),
    )
    tools_used = ", ".join(c["tool"] for c in result.tool_calls) or "none"
    failed_checks = sum(1 for q in quality if not q["passed"])
    audit(
        run_id, f"agent:{agent['id']}", "Submitted work",
        f"Attempt {attempt}. Tools used: {tools_used}. Quality checks: "
        f"{len(quality) - failed_checks} passed, {failed_checks} warning(s). "
        f"Tokens: {result.input_tokens} in, {result.output_tokens} out.",
    )
    set_run(run_id, status="awaiting_review")


def _record_failure(run_id, stage_index, agent, attempt, message):
    db.execute(
        "INSERT INTO stage_outputs (run_id, stage_index, agent_id, attempt, status, error, created_at) "
        "VALUES (?, ?, ?, ?, 'failed', ?, ?)",
        (run_id, stage_index, agent["id"], attempt, message[:1000], db.now()),
    )
    audit(run_id, f"agent:{agent['id']}", "Failed", message[:500])
    set_run(run_id, status="failed")


def _require_review(run_id):
    run = get_run(run_id)
    if run["status"] != "awaiting_review":
        raise WorkflowError("This run is not waiting for a review.")
    output = current_output(run_id)
    if not output or output["status"] != "awaiting_review":
        raise WorkflowError("There is no work waiting for a review.")
    return run, output


def approve(run_id, edited_json=None):
    run, output = _require_review(run_id)
    agent = get_agent(output["agent_id"])
    edited = False

    if edited_json is not None and edited_json.strip():
        try:
            new_output = json.loads(edited_json)
        except json.JSONDecodeError as error:
            raise WorkflowError(f"The edited work is not valid JSON: {error.msg} (line {error.lineno}).")
        errors = validate(new_output, agent["output_schema"])
        if errors:
            raise WorkflowError("The edited work is missing required information: " + "; ".join(errors[:5]))
        if new_output != output["output"]:
            edited = True
            earlier = approved_outputs(run_id, output["stage_index"])
            quality = run_checks(agent, new_output, {r["agent_id"]: r["output"] for r in earlier})
            db.execute(
                "UPDATE stage_outputs SET output = ?, quality = ?, edited = 1 WHERE id = ?",
                (db.dumps(new_output), db.dumps(quality), output["id"]),
            )

    db.execute(
        "UPDATE stage_outputs SET status = 'approved', decided_at = ? WHERE id = ?", (db.now(), output["id"])
    )
    audit(run_id, "human", "Edited and approved" if edited else "Approved", agent["name"])

    team = get_team(run["team_id"])
    next_stage = output["stage_index"] + 1
    if next_stage < len(team["stages"]):
        execute_stage(run_id, next_stage)
    else:
        set_run(run_id, status="completed")
        audit(run_id, "system", "Completed run", "All stages approved by a human.")


def reject(run_id, feedback):
    feedback = (feedback or "").strip()
    if len(feedback) < 5:
        raise WorkflowError("Enter feedback so the agent knows what to change.")
    if len(feedback) > 2000:
        raise WorkflowError("Feedback must be 2000 characters or fewer.")
    run, output = _require_review(run_id)
    agent = get_agent(output["agent_id"])

    db.execute(
        "UPDATE stage_outputs SET status = 'rejected', feedback = ?, decided_at = ? WHERE id = ?",
        (feedback, db.now(), output["id"]),
    )
    audit(run_id, "human", "Rejected with feedback", f"{agent['name']}: {feedback}")

    if output["attempt"] >= MAX_ATTEMPTS:
        set_run(run_id, status="stopped")
        audit(run_id, "system", "Stopped run", f"{agent['name']} reached {MAX_ATTEMPTS} attempts.")
        return
    execute_stage(run_id, output["stage_index"], feedback=feedback, previous_attempt=output["output"])


def retry(run_id):
    run = get_run(run_id)
    if run["status"] != "failed":
        raise WorkflowError("Only a failed stage can be retried.")
    audit(run_id, "human", "Retried stage", f"Stage {run['current_stage'] + 1}")
    execute_stage(run_id, run["current_stage"])


def stop(run_id):
    """Stop a run and close any stage still waiting for review.

    Without closing the stage, the progress list kept saying "Waiting for your
    review" on a run that can no longer be reviewed, which misleads the user.
    """
    run = get_run(run_id)
    if run["status"] in ("completed", "stopped"):
        raise WorkflowError("This run has already finished.")
    db.execute(
        "UPDATE stage_outputs SET status = 'stopped', decided_at = ? "
        "WHERE run_id = ? AND status = 'awaiting_review'",
        (db.now(), run_id),
    )
    set_run(run_id, status="stopped")
    audit(run_id, "human", "Stopped run", "")
