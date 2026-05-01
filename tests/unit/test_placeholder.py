def test_package_imports():
    import backbonesdk
    assert backbonesdk is not None


def test_cli_entrypoint_importable():
    from backbonesdk.cli.main import app
    assert app is not None


def test_cli_entrypoint_invocable():
    from typer.testing import CliRunner
    from backbonesdk.cli.main import app

    result = CliRunner().invoke(app, ["--help"])
    assert result.exit_code == 0
