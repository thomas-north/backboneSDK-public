from src.report import render_user_report, render_admin_report


def test_user_report_contains_score():
    result = render_user_report("alice", 95)
    assert "Score: 95" in result
    assert "alice" in result


def test_admin_report_contains_role():
    result = render_admin_report("bob", "admin")
    assert "Role: admin" in result
    assert "bob" in result


def test_reports_have_separator():
    user = render_user_report("x", 0)
    admin = render_admin_report("x", "viewer")
    assert user.startswith("=")
    assert admin.startswith("=")
