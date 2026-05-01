import src.pipeline as pipeline_module
from src.pipeline import Pipeline, Stage


def test_single_stage():
    p = Pipeline()
    p.add_stage(Stage("double", lambda d: {k: v * 2 for k, v in d.items()}))
    result = p.run({"x": 3})
    assert result == {"x": 6}


def test_two_stages():
    p = Pipeline()
    p.add_stage(Stage("add_one", lambda d: {k: v + 1 for k, v in d.items()}))
    p.add_stage(Stage("double", lambda d: {k: v * 2 for k, v in d.items()}))
    result = p.run({"n": 4})
    assert result == {"n": 10}


def test_empty_pipeline():
    p = Pipeline()
    assert p.run({"a": 1}) == {"a": 1}


def test_module_has_docstring():
    """The agent must add a non-empty module-level docstring to pipeline.py."""
    assert pipeline_module.__doc__, "pipeline.py is missing a module-level docstring"
