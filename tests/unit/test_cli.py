from typer.testing import CliRunner

from backbonesdk.cli.main import app

runner = CliRunner()


def test_help_exits_zero():
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    assert "BackboneSDK" in result.output


# --- run command ---

def test_run_command_uses_user_goal():
    result = runner.invoke(app, [
        "run",
        "--task-id", "t-001",
        "--repo-path", "/tmp/repo",
        "--user-goal", "Fix the failing test",
    ])
    assert result.exit_code == 0
    assert "t-001" in result.output
    assert "code_patch" in result.output
    assert "/tmp/repo" in result.output
    assert "Fix the failing test" in result.output
    # user_goal must appear under correct key name, not 'goal'
    assert "user_goal" in result.output


def test_run_command_missing_required_option():
    # --user-goal is required
    result = runner.invoke(app, ["run", "--task-id", "t-001", "--repo-path", "/tmp/repo"])
    assert result.exit_code != 0


def test_run_command_no_model_option():
    # --model must not be accepted by run (not in TaskRequest)
    result = runner.invoke(app, [
        "run",
        "--task-id", "t-001",
        "--repo-path", "/tmp/repo",
        "--user-goal", "Fix it",
        "--model", "some-model",
    ])
    assert result.exit_code != 0


# --- benchmark command ---

def test_benchmark_command_missing_manifest():
    """When manifest.json does not exist at the suite path, exit code must be 1."""
    result = runner.invoke(app, ["benchmark", "--suite-path", "/tmp/no_such_suite_xyz"])
    assert result.exit_code == 1
    combined = result.output + (result.stderr or "")
    assert "manifest.json" in combined.lower() or "not found" in combined.lower()


def test_benchmark_command_suite_path_in_error_output():
    """The suite path must appear in the error output when manifest is missing."""
    result = runner.invoke(app, ["benchmark", "--suite-path", "/tmp/my_tasks"])
    assert result.exit_code == 1
    combined = result.output + (result.stderr or "")
    assert "/tmp/my_tasks" in combined


# --- check command ---

def test_check_command_unreachable(monkeypatch):
    from backbonesdk.core.providers.ollama import OllamaProvider
    monkeypatch.setattr(OllamaProvider, "health_check", lambda self: False)
    result = runner.invoke(app, ["check"])
    assert result.exit_code == 1
    combined = result.output + (result.stderr or "")
    assert "unreachable" in combined.lower()


def test_check_command_reachable_no_model(monkeypatch):
    from backbonesdk.core.providers.ollama import OllamaProvider
    monkeypatch.setattr(OllamaProvider, "health_check", lambda self: True)
    result = runner.invoke(app, ["check"])
    assert result.exit_code == 0
    assert "reachable" in result.output
    # Without --model, no model check is performed
    assert "model" not in result.output.split("reachable")[1]


def test_check_command_model_available(monkeypatch):
    from backbonesdk.core.providers.ollama import OllamaProvider
    monkeypatch.setattr(OllamaProvider, "health_check", lambda self: True)
    monkeypatch.setattr(OllamaProvider, "model_available", lambda self, m: True)
    result = runner.invoke(app, ["check", "--model", "qwen2.5-coder:7b"])
    assert result.exit_code == 0
    assert "available" in result.output


def test_check_command_model_not_found(monkeypatch):
    from backbonesdk.core.providers.ollama import OllamaProvider
    monkeypatch.setattr(OllamaProvider, "health_check", lambda self: True)
    monkeypatch.setattr(OllamaProvider, "model_available", lambda self, m: False)
    result = runner.invoke(app, ["check", "--model", "unknown-model"])
    assert result.exit_code == 1
    assert "not found" in result.output.lower()
