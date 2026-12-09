"""Flask web app for the AI Delivery Team.

Run it with:  python app.py   then open http://127.0.0.1:5000
"""

import os
import secrets

from dotenv import load_dotenv
from flask import Flask, Response, abort, flash, jsonify, redirect, render_template, request, session, url_for

load_dotenv()

from delivery_team import db, llm, orchestrator  # noqa: E402  (load .env first)
from delivery_team.config import ConfigError, get_agent, load_agents, load_teams  # noqa: E402
from delivery_team.export import to_markdown  # noqa: E402
from delivery_team.guardrails import MAX_INPUT_CHARS  # noqa: E402
from delivery_team.orchestrator import WorkflowError  # noqa: E402

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
app.config["MAX_CONTENT_LENGTH"] = 200 * 1024
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

db.init_db()

STATUS_LABELS = {
    "working": "Agent working",
    "awaiting_review": "Waiting for your review",
    "completed": "Completed",
    "failed": "Failed",
    "stopped": "Stopped",
    "approved": "Approved",
    "rejected": "Rejected",
}


# ---------- Security ----------

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)
    return session["csrf_token"]


@app.before_request
def check_csrf():
    if request.method == "POST":
        sent = request.form.get("csrf_token", "")
        if not sent or not secrets.compare_digest(sent, session.get("csrf_token", "")):
            abort(400, description="Your session has expired. Go back, refresh the page and try again.")


@app.after_request
def security_headers(response):
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; script-src 'self' https://cdn.jsdelivr.net; "
        "style-src 'self' 'unsafe-inline'; img-src 'self' data:; frame-ancestors 'none'; form-action 'self'"
    )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "same-origin"
    return response


@app.context_processor
def template_globals():
    return {
        "csrf_token": csrf_token,
        "mock_mode": llm.mock_mode(),
        "model_name": llm.model_name(),
        "status_labels": STATUS_LABELS,
    }


# ---------- Pages ----------

@app.route("/")
def index():
    teams = load_teams()
    return render_template("index.html", runs=orchestrator.list_runs(), teams=teams)


@app.route("/teams")
def teams_page():
    return render_template("teams.html", teams=load_teams(), agents=load_agents())


@app.route("/new/<team_id>")
def new_run(team_id):
    teams = load_teams()
    if team_id not in teams:
        abort(404)
    team = teams[team_id]
    brief = team.get("example_input", "") if request.args.get("example") else ""
    title = f"Example: {team['name']}" if request.args.get("example") else ""
    return render_template(
        "new.html", team=team, agents=[get_agent(a) for a in team["stages"]],
        title=title, brief=brief, max_chars=MAX_INPUT_CHARS, errors=[],
    )


@app.route("/runs", methods=["POST"])
def create_run():
    team_id = request.form.get("team_id", "")
    title = request.form.get("title", "")
    brief = request.form.get("brief", "")
    try:
        run_id = orchestrator.start_run(team_id, title, brief)
    except (WorkflowError, ConfigError) as error:
        teams = load_teams()
        if team_id not in teams:
            abort(404)
        team = teams[team_id]
        return render_template(
            "new.html", team=team, agents=[get_agent(a) for a in team["stages"]],
            title=title, brief=brief, max_chars=MAX_INPUT_CHARS, errors=[str(error)],
        ), 400
    return redirect(url_for("view_run", run_id=run_id))


@app.route("/runs/<int:run_id>")
def view_run(run_id):
    try:
        run = orchestrator.get_run(run_id)
    except WorkflowError:
        abort(404)
    teams = load_teams()
    team = teams[run["team_id"]]
    agents = {a: get_agent(a) for a in team["stages"]}
    outputs = orchestrator.stage_outputs(run_id)
    stages = []
    for index, agent_id in enumerate(team["stages"]):
        attempts = [o for o in outputs if o["stage_index"] == index]
        latest = attempts[-1] if attempts else None
        stages.append({
            "index": index,
            "agent": agents[agent_id],
            "latest": latest,
            "earlier": attempts[:-1],
            "status": latest["status"] if latest else "waiting",
        })
    return render_template(
        "run.html", run=run, team=team, stages=stages,
        audit=orchestrator.audit_log(run_id), max_attempts=orchestrator.MAX_ATTEMPTS,
    )


def _workflow_action(run_id, action, *args):
    try:
        action(run_id, *args)
    except WorkflowError as error:
        flash(str(error), "error")
    return redirect(url_for("view_run", run_id=run_id) + "#review")


@app.route("/runs/<int:run_id>/approve", methods=["POST"])
def approve_run(run_id):
    return _workflow_action(run_id, orchestrator.approve, request.form.get("edited_json"))


@app.route("/runs/<int:run_id>/reject", methods=["POST"])
def reject_run(run_id):
    return _workflow_action(run_id, orchestrator.reject, request.form.get("feedback", ""))


@app.route("/runs/<int:run_id>/retry", methods=["POST"])
def retry_run(run_id):
    return _workflow_action(run_id, orchestrator.retry)


@app.route("/runs/<int:run_id>/stop", methods=["POST"])
def stop_run(run_id):
    return _workflow_action(run_id, orchestrator.stop)


@app.route("/runs/<int:run_id>/export.md")
def export_run(run_id):
    try:
        run = orchestrator.get_run(run_id)
    except WorkflowError:
        abort(404)
    markdown = to_markdown(run, orchestrator.stage_outputs(run_id), orchestrator.audit_log(run_id))
    filename = f"run-{run_id}-{run['team_id']}.md"
    return Response(
        markdown, mimetype="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.route("/accessibility")
def accessibility():
    return render_template("accessibility.html")


@app.route("/healthz")
def health():
    return jsonify(status="ok", mock_mode=llm.mock_mode())


@app.errorhandler(400)
@app.errorhandler(404)
@app.errorhandler(413)
@app.errorhandler(500)
def error_page(error):
    code = getattr(error, "code", 500)
    messages = {
        400: getattr(error, "description", "Something was wrong with that request."),
        404: "Page not found. Check the address, or go back to the home page.",
        413: "That was too much text to send. Shorten it and try again.",
        500: "Sorry, something went wrong. Try again later.",
    }
    return render_template("error.html", code=code, message=messages.get(code, messages[500])), code


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=debug)
