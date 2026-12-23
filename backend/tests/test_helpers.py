import shutil
import subprocess

import pytest

from app.services.deploy_script import invalid_fields, missing_fields, render_deploy_script
from app.services.planner import clean_modules, excluded_sets, is_excluded, scale_signal
from app.services.text import keywords, parse_labeled, parse_pipe_lines


def test_pipe_lines_ignore_prose_and_headers():
    rows = parse_pipe_lines("Here you go:\n| Module | Feature |\n|---|---|\n- Users | Login | Sign in\n1. Reports | Weekly | Weekly report")
    assert rows == [["Users", "Login", "Sign in"], ["Reports", "Weekly", "Weekly report"]]


def test_labeled_lines():
    got = parse_labeled("**Actor:** Doctor\nTrigger: Opens a visit\nExpected result: Note saved\nstill saved later\nBusiness rules: None", ["Actor", "Trigger", "Expected result", "Business rules"])
    assert got["Actor"] == "Doctor" and got["Expected result"] == "Note saved still saved later"


def test_exclusions_remove_payment_features_only():
    ex = excluded_sets("Two months please. No online payments in the first version.")
    assert is_excluded("Payment Gateway Integration", "", ex)
    assert not is_excluded("Weekly Report", "Report for the owner", ex)


@pytest.mark.parametrize("text,large", [("small clinic with 3 doctors", False), ("about 20 users", False), ("5,000 users", True), ("50 concurrent users", True), ("millions of records", True), ("10 lakh customers", True)])
def test_scale_signal(text, large):
    assert bool(scale_signal(text)) is large


def test_module_names_are_cleaned():
    assert clean_modules("- Appointments\n- Core features\n2. Reminders: SMS\nExcluded\nAppointments") == ["Appointments", "Reminders"]


def test_keywords_stem_plurals():
    assert "payment" in keywords("online payments")


CFG = {"project_dir": "/srv/x", "repo_url": "git@github.com:a/b.git", "branch": "main", "service_name": "x-api", "health_url": "http://127.0.0.1:8000/health", "db_file": "/var/lib/x/app.db"}


def test_deploy_script_needs_server_details():
    assert set(missing_fields({}, "sqlite")) == {"project_dir", "repo_url", "service_name", "health_url", "db_file"}
    assert "db_file" not in missing_fields({}, "postgres")
    assert invalid_fields({"project_dir": "/a\nb"}) == ["project_dir"]


def test_deploy_script_is_valid_bash_and_safe():
    cfg = dict(CFG, project_dir="/srv/it's mine; rm -rf /")
    script = render_deploy_script("Demo", cfg)
    assert "@@" not in script
    assert "'/srv/it'\"'\"'s mine; rm -rf /'" in script  # quoted, never executed
    bash = shutil.which("bash")
    if bash:
        r = subprocess.run([bash, "-n"], input=script.encode(), capture_output=True)
        assert r.returncode == 0, r.stderr.decode()


def test_placeholder_rows_are_dropped():
    from app.services.planner import _rows_to_features

    rows = [["Feature name", "One-sentence description"], ["Record a loan", "The librarian records a loan."], ["Module", "Feature name", "x"]]
    assert _rows_to_features(rows) == [("General", "Record a loan", "The librarian records a loan.")]


def test_alerts_reminders_notifications_are_the_same_exclusion():
    from app.services.planner import excluded_sets, is_excluded

    ex = excluded_sets("No payments. No email. No notifications.")
    assert is_excluded("Overdue Alerts", "Sends alerts to the librarian.", ex)
    assert is_excluded("Return reminders", "", ex)
    assert not is_excluded("Overdue loans list", "Shows loans past 14 days on screen.", ex)


def test_uncertain_attribution_defaults_to_ai():
    from app.services.planner import tag_source
    from app.services.text import keywords

    said = keywords("record a loan with title, borrower and date; mark returns; view overdue loans")
    assert tag_source("Record loan", "", said)[0] == "user"
    assert tag_source("Overdue Alerts", "", said)[0] == "ai"  # only half the words were the user's


def test_questions_are_split_and_classified():
    from app.services.planner import is_factual, split_questions

    qs = split_questions("Understood.\n1. Who will create the posts, and what are their pain points?\n2. How should slugs handle special characters?\n- Do you want drafts?")
    assert qs[0].startswith("Who will create") and any("slugs" in q for q in qs) and len(qs) <= 3
    assert is_factual("Who will create the posts?") and is_factual("What are the main use cases?")
    assert not is_factual("How should slugs handle special characters?")


def test_suggestion_facts_from_user_words_and_labelled_proposals(monkeypatch):
    import asyncio

    from app.services import llm, planner

    async def fake_ask(system, user, **_):
        if "using ONLY the TEXT" in system:
            return "We have invented a marketing team." if "Who" in user else "NONE"
        return "Here is one: We would replace special characters with hyphens. Done"

    monkeypatch.setattr(llm, "ask", fake_ask)
    idea = "An admin creates blog posts with a title and a thumbnail image."
    # the factual answer invents a team that the user never mentioned, so it is dropped; the design question is proposed
    text, proposal = asyncio.run(planner.build_suggestion(["Who will create the posts?", "How should slugs handle special characters?"], idea, []))
    assert text == "We would replace special characters with hyphens." and proposal is True
