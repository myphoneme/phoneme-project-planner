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
