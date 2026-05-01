from __future__ import annotations

import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from experiments.external_bridge.swebench_bridge import (
    _BOILERPLATE_NAMES,
    _BRIDGE_RETRY_MAX,
    _HYPOTHESIS_SCHEMA,
    _LARGE_FILE_THRESHOLD_BYTES,
    _derive_source_module_names,
    _docker_image_exists,
    _extract_first_json_object,
    _resolve_docker_image_ref,
    _extract_query_symbols,
    _build_missing_test_from_problem_statement,
    _rewrite_buggy_exception_expectation,
    _resolve_env_image_key,
    _scan_test_file_imports,
    build_semantic_hypothesis_goals,
    build_structured_hypothesis_goals,
    build_tolerant_hypothesis_goals,
    build_evidence_pack,
    build_prediction,
    classify_verifier_output,
    extract_failure_signature,
    extract_import_lines_for_names,
    extract_python_blocks,
    extract_referenced_helpers,
    extract_test_body,
    rank_hypothesis_result,
    run_docker_fail_to_pass,
    run_bridge_verifier,
    run_fail_to_pass_with_mode,
    run_local_fail_to_pass,
    run_local_fail_to_pass_classified,
    score_block,
    select_primary_block,
    split_fail_to_pass_existing_missing,
    splice_block,
    source_content_ranked_selector,
    synthesize_missing_test,
    try_add_missing_fail_to_pass_tests,
    write_prediction_jsonl,
    append_test_function,
)
from experiments.external_bridge.swebench_bridge import SWEBenchInstance


# ---------------------------------------------------------------------------
# Existing tests (preserved)
# ---------------------------------------------------------------------------


def test_prediction_jsonl_builder(tmp_path):
    prediction = build_prediction(
        "sympy__sympy-20590",
        "diff --git a/a.py b/a.py\n",
        "BackboneSDK/qwen2.5-coder:14b",
    )
    path = write_prediction_jsonl(prediction, tmp_path / "predictions.jsonl")
    row = json.loads(path.read_text().strip())
    assert row["instance_id"] == "sympy__sympy-20590"
    assert row["model_name_or_path"] == "BackboneSDK/qwen2.5-coder:14b"
    assert row["model_patch"].startswith("diff --git")


# ---------------------------------------------------------------------------
# _extract_query_symbols
# ---------------------------------------------------------------------------


def test_extract_query_symbols_from_problem_statement():
    problem = (
        "When requesting an application/json document, "
        "next(r.iter_content(16*1024, decode_unicode=True)) returns bytes, "
        "whereas r.text returns unicode."
    )
    symbols = _extract_query_symbols(problem, [])
    assert "iter_content" in symbols
    assert "decode_unicode" in symbols
    assert "unicode" in symbols


def test_extract_query_symbols_from_fail_to_pass():
    fail_to_pass = ["tests/test_requests.py::TestRequests::test_response_decode_unicode"]
    symbols = _extract_query_symbols("", fail_to_pass)
    # The full body "response_decode_unicode" and sub-parts should be present.
    assert "response_decode_unicode" in symbols
    assert "response" in symbols
    assert "decode" in symbols
    assert "unicode" in symbols


def test_extract_query_symbols_combined():
    problem = "Response.iter_content decode_unicode returns bytes not unicode"
    fail_to_pass = ["tests/test_x.py::Cls::test_response_decode_unicode"]
    symbols = _extract_query_symbols(problem, fail_to_pass)
    assert "iter_content" in symbols
    assert "response" in symbols
    assert "decode_unicode" in symbols


def test_extract_query_symbols_filters_stopwords():
    problem = "a bug in the code with an error"
    symbols = _extract_query_symbols(problem, [])
    # All of these are stopwords or too short — none should survive.
    assert "bug" not in symbols  # len=3 < 4
    assert "the" not in symbols
    assert "with" not in symbols


# ---------------------------------------------------------------------------
# source_content_ranked_selector
# ---------------------------------------------------------------------------


def _make_fake_repo(tmp_path: Path, files: dict[str, str]) -> Path:
    """Write a dict of {rel_path: content} into a temp directory."""
    for rel, content in files.items():
        full = tmp_path / rel
        full.parent.mkdir(parents=True, exist_ok=True)
        full.write_text(content)
    return tmp_path


def test_content_ranked_selector_prefers_models_over_init(tmp_path):
    """models.py with iter_content/decode_unicode should rank above __init__.py."""
    repo = _make_fake_repo(tmp_path, {
        "requests/__init__.py": "from .models import Response\nfrom .api import get\n",
        "requests/models.py": (
            "class Response:\n"
            "    def iter_content(self, chunk_size=1, decode_unicode=False):\n"
            "        for chunk in self.raw.stream(chunk_size):\n"
            "            if decode_unicode:\n"
            "                chunk = chunk.decode('utf-8')\n"
            "            yield chunk\n"
        ),
        "requests/adapters.py": "class HTTPAdapter:\n    def send(self, request): pass\n",
    })
    candidates = [
        "requests/__init__.py",
        "requests/models.py",
        "requests/adapters.py",
    ]
    problem = "iter_content decode_unicode returns bytes not unicode"
    fail_to_pass = ["tests/test_requests.py::TestRequests::test_response_decode_unicode"]

    selected, ranked = source_content_ranked_selector(problem, fail_to_pass, repo, candidates)

    assert "requests/models.py" in selected
    assert selected[0] == "requests/models.py", (
        f"models.py should be ranked first, got: {selected}"
    )


def test_content_ranked_selector_excludes_test_files(tmp_path):
    repo = _make_fake_repo(tmp_path, {
        "requests/models.py": "class Response:\n    def iter_content(self): pass\n",
        "tests/test_requests.py": "def test_response_decode_unicode(): pass\n",
    })
    candidates = ["requests/models.py", "tests/test_requests.py"]
    selected, _ = source_content_ranked_selector("iter_content", [], repo, candidates)
    assert "tests/test_requests.py" not in selected


def test_content_ranked_selector_applies_boilerplate_penalty(tmp_path):
    """__init__.py with zero content hits should rank below a file with even one hit."""
    repo = _make_fake_repo(tmp_path, {
        "requests/__init__.py": "from .models import Response\n",
        "requests/utils.py": "def iter_content_helper(): pass\n",  # has the symbol
    })
    candidates = ["requests/__init__.py", "requests/utils.py"]
    selected, ranked = source_content_ranked_selector(
        "iter_content decode_unicode", [], repo, candidates
    )
    # utils.py has a content hit; __init__.py has zero hits and gets boilerplate penalty.
    assert selected[0] == "requests/utils.py"


def test_content_ranked_selector_boilerplate_survives_if_content_matches(tmp_path):
    """__init__.py that actually contains the symbol should NOT be penalized."""
    repo = _make_fake_repo(tmp_path, {
        "pkg/__init__.py": "def iter_content(self, decode_unicode=False): pass\n",
        "pkg/utils.py": "def helper(): pass\n",
    })
    candidates = ["pkg/__init__.py", "pkg/utils.py"]
    selected, _ = source_content_ranked_selector("iter_content decode_unicode", [], repo, candidates)
    assert "pkg/__init__.py" in selected


def test_content_ranked_selector_top_n_respected(tmp_path):
    repo = _make_fake_repo(tmp_path, {
        f"pkg/file{i}.py": f"def func_{i}(): pass\n"
        for i in range(10)
    })
    candidates = [f"pkg/file{i}.py" for i in range(10)]
    selected, _ = source_content_ranked_selector("something", [], repo, candidates, top_n=2)
    assert len(selected) == 2


def test_boilerplate_names_set_contains_expected_entries():
    assert "__init__.py" in _BOILERPLATE_NAMES
    assert "setup.py" in _BOILERPLATE_NAMES
    assert "compat.py" in _BOILERPLATE_NAMES


# ---------------------------------------------------------------------------
# Section-level synthesis helpers
# ---------------------------------------------------------------------------

_SAMPLE_SOURCE = """\
class Response:
    def __init__(self):
        self.content = b""

    def iter_content(self, chunk_size=1, decode_unicode=False):
        for chunk in self.raw.stream(chunk_size):
            if decode_unicode:
                chunk = chunk.decode("utf-8")
            yield chunk

    def json(self, **kwargs):
        return _json.loads(self.text, **kwargs)


def helper():
    pass
"""


def test_extract_python_blocks_finds_all_methods():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    names = {b.name for b in blocks}
    assert "iter_content" in names
    assert "__init__" in names
    assert "json" in names
    assert "helper" in names


def test_extract_python_blocks_line_ranges_are_correct():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    by_name = {b.name: b for b in blocks}
    iter_block = by_name["iter_content"]
    lines = _SAMPLE_SOURCE.splitlines()
    block_text = "\n".join(lines[iter_block.start_line:iter_block.end_line])
    assert "def iter_content" in block_text
    assert "decode_unicode" in block_text
    # Lines before the block (class header, __init__) should NOT be included.
    assert "class Response" not in block_text


def test_extract_python_blocks_returns_empty_on_syntax_error():
    blocks = extract_python_blocks("def foo(:\n    pass\n")
    assert blocks == []


def test_score_block_ranks_relevant_method_highest():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    query = {"iter_content", "decode_unicode", "chunk"}
    scored = sorted(blocks, key=lambda b: -score_block(b, _SAMPLE_SOURCE, query))
    assert scored[0].name == "iter_content"


def test_score_block_unrelated_method_scores_lower():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    by_name = {b.name: b for b in blocks}
    query = {"iter_content", "decode_unicode"}
    helper_score = score_block(by_name["helper"], _SAMPLE_SOURCE, query)
    iter_score = score_block(by_name["iter_content"], _SAMPLE_SOURCE, query)
    assert iter_score > helper_score


def test_select_primary_block_prefers_highest_scoring_block():
    query = {"iter_content", "decode_unicode", "chunk"}
    selected = select_primary_block(_SAMPLE_SOURCE, query)
    assert selected is not None
    assert selected.name == "iter_content"


def test_splice_block_replaces_targeted_function():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    by_name = {b.name: b for b in blocks}
    helper_block = by_name["helper"]
    new_text = "def helper():\n    return 42"
    result = splice_block(_SAMPLE_SOURCE, helper_block, new_text)
    assert "return 42" in result
    # Original helper body should be gone.
    assert "pass" not in result or "pass" in result.split("def helper")[0]


def test_splice_block_preserves_surrounding_content():
    blocks = extract_python_blocks(_SAMPLE_SOURCE)
    by_name = {b.name: b for b in blocks}
    iter_block = by_name["iter_content"]
    new_text = (
        "    def iter_content(self, chunk_size=1, decode_unicode=False):\n"
        "        for chunk in self.raw.stream(chunk_size):\n"
        "            yield chunk.decode('utf-8') if decode_unicode else chunk"
    )
    result = splice_block(_SAMPLE_SOURCE, iter_block, new_text)
    # Class and __init__ still present above.
    assert "class Response" in result
    assert "def __init__" in result
    # json method still present below.
    assert "def json" in result
    # New iter_content logic present.
    assert "decode_unicode else chunk" in result


def test_splice_block_different_line_count_does_not_corrupt():
    """Replacement with fewer lines than original must not lose content below."""
    source = "def a():\n    x = 1\n    y = 2\n    z = 3\n\ndef b():\n    pass\n"
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    new_a = "def a():\n    return 0"
    result = splice_block(source, by_name["a"], new_a)
    assert "def b" in result
    assert "pass" in result


def test_large_file_threshold_constant_is_reasonable():
    # The threshold should be above a typical small fixture (< 2KB) but
    # below a large real-repo file (30KB).  Smoke-check the value.
    assert 4_000 < _LARGE_FILE_THRESHOLD_BYTES < 20_000


# ---------------------------------------------------------------------------
# Evidence pack helpers
# ---------------------------------------------------------------------------


def _make_fake_instance(fail_to_pass: list[str] | None = None) -> SWEBenchInstance:
    return SWEBenchInstance(
        instance_id="test__repo-001",
        repo="org/repo",
        base_commit="abc123",
        problem_statement="iter_content decode_unicode returns bytes",
        fail_to_pass=fail_to_pass or [],
    )


def test_extract_test_body_finds_method(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "class TestFoo:\n"
        "    def test_some_other(self):\n"
        "        pass\n"
        "    def test_bar_baz(self):\n"
        "        assert 1 + 1 == 2\n"
        "        assert True\n"
    )
    body = extract_test_body(tmp_path, "tests/test_foo.py::TestFoo::test_bar_baz")
    assert body is not None
    assert "def test_bar_baz" in body
    assert "assert 1 + 1 == 2" in body
    # Other test method should not be present.
    assert "test_some_other" not in body


def test_extract_test_body_returns_none_for_missing_method(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_a():\n    pass\n")
    body = extract_test_body(tmp_path, "tests/test_foo.py::test_nonexistent")
    assert body is None


def test_extract_test_body_returns_none_for_missing_file(tmp_path):
    body = extract_test_body(tmp_path, "tests/no_such_file.py::test_x")
    assert body is None


def test_extract_referenced_helpers_finds_local_functions():
    source = (
        "def stream_decode(chunks, resp):\n"
        "    for c in chunks:\n"
        "        yield c.decode()\n\n"
        "def iter_content(self, chunk_size=1, decode_unicode=False):\n"
        "    chunks = self.raw.stream(chunk_size)\n"
        "    if decode_unicode:\n"
        "        chunks = stream_decode(chunks, self)\n"
        "    return chunks\n"
    )
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    block_text = "\n".join(source.splitlines()[by_name["iter_content"].start_line:by_name["iter_content"].end_line])
    helpers = extract_referenced_helpers(block_text, source)
    helper_names = [h.split("\n")[0] for h in helpers]
    assert any("stream_decode" in n for n in helper_names)


def test_extract_referenced_helpers_excludes_non_local():
    """Calls to functions not defined in the source file should not appear."""
    source = (
        "def iter_content(self):\n"
        "    return self.raw.stream()\n"
    )
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    block_text = "\n".join(source.splitlines()[by_name["iter_content"].start_line:by_name["iter_content"].end_line])
    helpers = extract_referenced_helpers(block_text, source)
    # 'stream' is an attribute call on self.raw, not defined in source — no helpers.
    assert helpers == []


def test_extract_import_lines_for_names():
    source = (
        "from requests.utils import stream_decode_response_unicode, to_key_val_list\n"
        "import json\n"
        "from requests.compat import cookiejar_from_dict\n"
    )
    lines = extract_import_lines_for_names(source, {"stream_decode_response_unicode"})
    assert len(lines) == 1
    assert "stream_decode_response_unicode" in lines[0]


def test_extract_import_lines_no_match():
    source = "import json\nimport os\n"
    lines = extract_import_lines_for_names(source, {"nonexistent_func"})
    assert lines == []


def test_build_evidence_pack_includes_test_body(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "class Tests:\n"
        "    def test_iter(self):\n"
        "        r = get_response()\n"
        "        assert isinstance(next(r.iter_content(decode_unicode=True)), str)\n"
    )
    source = _SAMPLE_SOURCE
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    inst = _make_fake_instance(fail_to_pass=["tests/test_foo.py::Tests::test_iter"])
    evidence, components = build_evidence_pack(inst, tmp_path, by_name["iter_content"], source)
    assert "failing_test" in components
    assert "test_iter" in evidence


def test_build_evidence_pack_includes_failure_excerpt(tmp_path):
    source = _SAMPLE_SOURCE
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    inst = _make_fake_instance()
    failure = "FAILED tests/test_x.py::test_y - AssertionError: expected str got bytes"
    evidence, components = build_evidence_pack(
        inst, tmp_path, by_name["iter_content"], source, failure_output=failure
    )
    assert "failure_excerpt" in components
    assert "AssertionError" in evidence


def test_build_evidence_pack_no_failure_no_excerpt(tmp_path):
    source = _SAMPLE_SOURCE
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    inst = _make_fake_instance()
    evidence, components = build_evidence_pack(
        inst, tmp_path, by_name["iter_content"], source, failure_output=""
    )
    assert "failure_excerpt" not in components


def test_run_local_fail_to_pass_passing_test(tmp_path):
    test_file = tmp_path / "test_trivial.py"
    test_file.write_text("def test_ok():\n    assert 1 == 1\n")
    passed, output = run_local_fail_to_pass(tmp_path, ["test_trivial.py::test_ok"])
    assert passed is True


def test_run_local_fail_to_pass_failing_test(tmp_path):
    test_file = tmp_path / "test_fail.py"
    test_file.write_text("def test_bad():\n    assert 1 == 2\n")
    passed, output = run_local_fail_to_pass(tmp_path, ["test_fail.py::test_bad"])
    assert passed is False
    assert "AssertionError" in output or "assert" in output.lower()


def test_bridge_retry_max_constant():
    # The retry max should be small (1-3) to keep bridge runs bounded.
    assert 1 <= _BRIDGE_RETRY_MAX <= 3


# ---------------------------------------------------------------------------
# Missing FAIL_TO_PASS test helpers
# ---------------------------------------------------------------------------


def test_split_fail_to_pass_existing_missing(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "def test_existing():\n"
        "    assert True\n"
    )
    existing, missing = split_fail_to_pass_existing_missing(
        tmp_path,
        [
            "tests/test_foo.py::test_existing",
            "tests/test_foo.py::test_missing",
            "tests/test_nope.py::test_absent",
        ],
    )
    assert existing == ["tests/test_foo.py::test_existing"]
    assert "tests/test_foo.py::test_missing" in missing
    assert "tests/test_nope.py::test_absent" in missing


def test_append_test_function_appends_with_spacing():
    source = "def test_existing():\n    assert True\n"
    new_test = "def test_added():\n    assert False\n"
    result = append_test_function(source, new_test)
    assert "def test_existing" in result
    assert "def test_added" in result
    assert result.endswith("\n")


def test_build_missing_test_from_problem_statement_renames_repro_test():
    problem = (
        "Minimal code to reproduce the issue:\n"
        "```python\n"
        "class SomeClass:\n"
        "    def __repr__(self):\n"
        "        raise RuntimeError('boom')\n\n"
        "def test():\n"
        "    SomeClass()\n"
        "```\n"
    )
    generated = _build_missing_test_from_problem_statement(
        problem,
        "test_broken_getattribute",
    )
    assert generated.startswith("def test_broken_getattribute")
    assert "SomeClass()" in generated


def test_rewrite_buggy_exception_expectation_for_internalerror_issue():
    generated = (
        "def test_broken_getattribute():\n"
        "    with pytest.raises(RuntimeError) as excinfo:\n"
        "        saferepr(BrokenClass())\n"
        "    assert 'No active exception to reraise' in str(excinfo.value)\n"
    )
    rewritten = _rewrite_buggy_exception_expectation(
        generated,
        "INTERNALERROR when exception in __repr__",
    )
    assert "pytest.raises" not in rewritten
    assert 'assert "RuntimeError" in result' in rewritten
    assert "result = saferepr(BrokenClass())" in rewritten


def test_synthesize_missing_test_returns_appended_source(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_existing():\n    assert True\n")
    instance = SWEBenchInstance(
        instance_id="org__repo-1",
        repo="org/repo",
        base_commit="abc123",
        problem_statement="Add regression coverage for a broken repr path.",
        fail_to_pass=["tests/test_foo.py::test_missing"],
    )
    with patch("experiments.external_bridge.swebench_bridge._ollama_generate_text", return_value=(
            "def test_missing():\n"
            "    assert True\n"
        )):
        candidate_source, generated = synthesize_missing_test(
            instance,
            tmp_path,
            "tests/test_foo.py::test_missing",
        )
    assert candidate_source is not None
    assert "def test_existing" in candidate_source
    assert "def test_missing" in candidate_source
    assert generated.startswith("def test_missing")


def test_synthesize_missing_test_falls_back_to_problem_statement(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_existing():\n    assert True\n")
    instance = SWEBenchInstance(
        instance_id="org__repo-1",
        repo="org/repo",
        base_commit="abc123",
        problem_statement=(
            "```python\n"
            "def test():\n"
            "    assert 1 == 1\n"
            "```"
        ),
        fail_to_pass=["tests/test_foo.py::test_missing"],
    )
    with patch(
        "experiments.external_bridge.swebench_bridge._ollama_generate_text",
        side_effect=TimeoutError("timed out"),
    ):
        candidate_source, generated = synthesize_missing_test(
            instance,
            tmp_path,
            "tests/test_foo.py::test_missing",
        )
    assert candidate_source is not None
    assert "def test_missing" in candidate_source
    assert generated.startswith("def test_missing")


def test_try_add_missing_fail_to_pass_tests_restores_on_config_block(tmp_path):
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    original = "def test_existing():\n    assert True\n"
    test_file.write_text(original)
    instance = SWEBenchInstance(
        instance_id="org__repo-1",
        repo="org/repo",
        base_commit="abc123",
        problem_statement="Add missing regression coverage.",
        fail_to_pass=["tests/test_foo.py::test_missing"],
    )
    retry_log = {"attempts": 1, "attempt_results": [], "verifier_classifications": [], "verifier_modes": []}
    synthesis_log = {}
    with patch(
        "experiments.external_bridge.swebench_bridge.synthesize_missing_test",
        return_value=("def test_existing():\n    assert True\n\ndef test_missing():\n    assert False\n", "def test_missing():\n    assert False\n"),
    ), patch(
        "experiments.external_bridge.swebench_bridge.run_bridge_verifier",
        return_value=(False, "collection failed", "config_blocked", "docker"),
    ):
        passed, output, classification, mode = try_add_missing_fail_to_pass_tests(
            instance,
            tmp_path,
            "fake-env-image",
            retry_log,
            synthesis_log,
        )
    assert passed is False
    assert classification == "config_blocked"
    assert test_file.read_text() == original


# ---------------------------------------------------------------------------
# classify_verifier_output
# ---------------------------------------------------------------------------


def test_classify_verifier_output_passed():
    assert classify_verifier_output("1 passed in 0.1s", returncode=0) == "passed"


def test_classify_verifier_output_env_blocked_module_not_found():
    output = "ModuleNotFoundError: No module named 'cgi'"
    assert classify_verifier_output(output, returncode=1) == "env_blocked"


def test_classify_verifier_output_env_blocked_import_error():
    output = "ImportError: cannot import name 'urlencode' from 'urllib'"
    assert classify_verifier_output(output, returncode=1) == "env_blocked"


def test_classify_verifier_output_env_blocked_timeout():
    output = "local test timed out after 120s"
    assert classify_verifier_output(output, returncode=1) == "env_blocked"


def test_classify_verifier_output_real_test_failure():
    output = (
        "FAILED tests/test_foo.py::test_bar - AssertionError: expected 'unicode' got b'bytes'\n"
        "1 failed in 0.3s"
    )
    assert classify_verifier_output(output, returncode=1) == "real_test_failure"


def test_classify_verifier_output_config_blocked_no_tests():
    output = "collected 0 items\n\n======== no tests ran ========"
    assert classify_verifier_output(output, returncode=5) == "config_blocked"


def test_classify_verifier_output_config_blocked_collection_error():
    output = "ERROR during collection\nsome fixture error"
    assert classify_verifier_output(output, returncode=2) == "config_blocked"


# ---------------------------------------------------------------------------
# run_local_fail_to_pass_classified
# ---------------------------------------------------------------------------


def test_run_local_fail_to_pass_classified_passing(tmp_path):
    test_file = tmp_path / "test_ok.py"
    test_file.write_text("def test_pass():\n    assert True\n")
    passed, output, classification = run_local_fail_to_pass_classified(
        tmp_path, ["test_ok.py::test_pass"]
    )
    assert passed is True
    assert classification == "passed"


def test_run_local_fail_to_pass_classified_real_failure(tmp_path):
    test_file = tmp_path / "test_fail.py"
    test_file.write_text("def test_bad():\n    assert 1 == 2\n")
    passed, output, classification = run_local_fail_to_pass_classified(
        tmp_path, ["test_fail.py::test_bad"]
    )
    assert passed is False
    assert classification == "real_test_failure"


def test_retry_loop_does_not_include_env_blocked_output_in_evidence(tmp_path):
    """env_blocked classification must not populate failure_excerpt in evidence pack."""
    source = _SAMPLE_SOURCE
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    inst = _make_fake_instance()

    # Simulate env_blocked output
    env_blocked_output = "ModuleNotFoundError: No module named 'cgi'"

    # build_evidence_pack receives empty failure_output (what the retry loop passes
    # when classification != real_test_failure)
    evidence, components = build_evidence_pack(
        inst, tmp_path, by_name["iter_content"], source, failure_output=""
    )
    assert "failure_excerpt" not in components
    assert "ModuleNotFoundError" not in evidence


# ---------------------------------------------------------------------------
# _derive_source_module_names
# ---------------------------------------------------------------------------


def test_derive_source_module_names_strips_test_prefix():
    fail_to_pass = ["testing/io/test_saferepr.py::test_simple_repr"]
    assert "saferepr" in _derive_source_module_names(fail_to_pass)


def test_derive_source_module_names_multiple_test_files():
    fail_to_pass = [
        "testing/io/test_saferepr.py::test_a",
        "testing/test_config.py::test_b",
    ]
    names = _derive_source_module_names(fail_to_pass)
    assert "saferepr" in names
    assert "config" in names


def test_derive_source_module_names_no_test_prefix_passes_through():
    # If the test file stem doesn't start with test_, keep the whole stem.
    fail_to_pass = ["testing/io/saferepr_tests.py::test_a"]
    names = _derive_source_module_names(fail_to_pass)
    assert "saferepr_tests" in names


def test_derive_source_module_names_empty():
    assert _derive_source_module_names([]) == set()


# ---------------------------------------------------------------------------
# _scan_test_file_imports
# ---------------------------------------------------------------------------


def test_scan_test_file_imports_finds_from_import(tmp_path):
    test_file = tmp_path / "testing" / "io" / "test_saferepr.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "from _pytest._io.saferepr import saferepr, DEFAULT_MAX_VALUE\n"
        "import pytest\n"
    )
    imported = _scan_test_file_imports(tmp_path, ["testing/io/test_saferepr.py::test_a"])
    assert "saferepr" in imported


def test_scan_test_file_imports_finds_module_parts(tmp_path):
    test_file = tmp_path / "tests" / "test_scales.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("from seaborn._core.scales import Continuous\n")
    imported = _scan_test_file_imports(tmp_path, ["tests/test_scales.py::test_x"])
    assert "scales" in imported


def test_scan_test_file_imports_missing_file_returns_empty(tmp_path):
    imported = _scan_test_file_imports(tmp_path, ["tests/no_such_file.py::test_x"])
    assert isinstance(imported, set)


# ---------------------------------------------------------------------------
# source_content_ranked_selector — test-target-aware ranking
# ---------------------------------------------------------------------------


def test_selector_module_name_correspondence_outranks_large_file(tmp_path):
    """saferepr.py must outrank python.py even if python.py has more content hits."""
    repo = _make_fake_repo(tmp_path, {
        "src/_pytest/_io/saferepr.py": "def saferepr(obj): pass\n",
        "src/_pytest/python.py": "# pytest python plugin\n" * 200,  # large file, many tokens
        "src/_pytest/config/__init__.py": "# config\n",
    })
    # Test file not present in repo — module-name correspondence drives ranking.
    candidates = [
        "src/_pytest/_io/saferepr.py",
        "src/_pytest/python.py",
        "src/_pytest/config/__init__.py",
    ]
    fail_to_pass = ["testing/io/test_saferepr.py::test_simple_repr"]
    selected, ranked = source_content_ranked_selector("saferepr repr", fail_to_pass, repo, candidates)
    assert selected[0] == "src/_pytest/_io/saferepr.py", (
        f"saferepr.py should rank first via module-name correspondence, got: {selected}"
    )


def test_selector_import_scan_boosts_imported_source(tmp_path):
    """A candidate imported by the test file should score above a generic large file."""
    test_file = tmp_path / "testing" / "io" / "test_saferepr.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("from _pytest._io.saferepr import saferepr\n")
    repo = _make_fake_repo(tmp_path, {
        "src/_pytest/_io/saferepr.py": "def saferepr(obj): pass\n",
        "src/_pytest/python.py": "# unrelated\n" * 100,
        "testing/io/test_saferepr.py": "from _pytest._io.saferepr import saferepr\n",
    })
    candidates = ["src/_pytest/_io/saferepr.py", "src/_pytest/python.py"]
    fail_to_pass = ["testing/io/test_saferepr.py::test_simple_repr"]
    selected, _ = source_content_ranked_selector("repr", fail_to_pass, repo, candidates)
    assert selected[0] == "src/_pytest/_io/saferepr.py"


def test_selector_works_without_fail_to_pass(tmp_path):
    """Existing content-ranked behavior must still work when fail_to_pass is empty."""
    repo = _make_fake_repo(tmp_path, {
        "requests/models.py": "def iter_content(self, decode_unicode=False): pass\n",
        "requests/__init__.py": "from .models import Response\n",
    })
    candidates = ["requests/models.py", "requests/__init__.py"]
    selected, _ = source_content_ranked_selector(
        "iter_content decode_unicode", [], repo, candidates
    )
    assert "requests/models.py" in selected


def test_selector_module_name_heuristic_is_generic(tmp_path):
    """The module-name correspondence heuristic must work for arbitrary test/source pairs."""
    repo = _make_fake_repo(tmp_path, {
        "mylib/parser.py": "def parse(text): pass\n",
        "mylib/unrelated.py": "# unrelated " * 50,
    })
    candidates = ["mylib/parser.py", "mylib/unrelated.py"]
    fail_to_pass = ["tests/test_parser.py::test_parse_empty"]
    selected, _ = source_content_ranked_selector("parse text", fail_to_pass, repo, candidates)
    assert selected[0] == "mylib/parser.py"


def test_retry_loop_includes_real_failure_output_in_evidence(tmp_path):
    """real_test_failure output must populate failure_excerpt in evidence pack."""
    test_file = tmp_path / "tests" / "test_foo.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text(
        "def test_iter():\n    assert False, 'expected unicode got bytes'\n"
    )
    source = _SAMPLE_SOURCE
    blocks = extract_python_blocks(source)
    by_name = {b.name: b for b in blocks}
    inst = _make_fake_instance(
        fail_to_pass=["tests/test_foo.py::test_iter"]
    )

    real_failure_output = "FAILED tests/test_foo.py::test_iter - AssertionError: expected unicode got bytes"

    evidence, components = build_evidence_pack(
        inst, tmp_path, by_name["iter_content"], source,
        failure_output=real_failure_output,
    )
    assert "failure_excerpt" in components
    assert "AssertionError" in evidence


# ---------------------------------------------------------------------------
# Docker-backed verifier
# ---------------------------------------------------------------------------


def test_docker_image_exists_returns_false_for_nonexistent():
    assert _docker_image_exists("nonexistent_image_that_does_not_exist:abc123") is False


def test_resolve_docker_image_ref_returns_none_for_nonexistent():
    assert _resolve_docker_image_ref("nonexistent_image_that_does_not_exist:abc123") is None


def test_run_fail_to_pass_with_mode_local_when_passed():
    """If local classification is 'passed', mode=local and no Docker needed."""
    passed, output, classification, mode = run_fail_to_pass_with_mode(
        "test__repo-001",
        Path("/tmp"),
        [],
        local_classification="passed",
        env_image_key=None,
    )
    assert passed is True
    assert mode == "local"
    assert classification == "passed"


def test_run_fail_to_pass_with_mode_verifier_blocked_no_image():
    """If local is env_blocked and no image key provided, returns verifier_blocked."""
    passed, output, classification, mode = run_fail_to_pass_with_mode(
        "test__repo-001",
        Path("/tmp"),
        ["tests/test_foo.py::test_x"],
        local_classification="env_blocked",
        env_image_key=None,
    )
    assert passed is False
    assert mode == "verifier_blocked"
    assert classification == "verifier_blocked"


def test_run_fail_to_pass_with_mode_verifier_blocked_image_absent():
    """If local is env_blocked and Docker image does not exist, returns verifier_blocked."""
    passed, output, classification, mode = run_fail_to_pass_with_mode(
        "test__repo-001",
        Path("/tmp"),
        ["tests/test_foo.py::test_x"],
        local_classification="env_blocked",
        env_image_key="sweb.env.py.x86_64.nonexistent_abc123:latest",
    )
    assert passed is False
    assert mode == "verifier_blocked"
    assert classification == "verifier_blocked"


def test_run_fail_to_pass_with_mode_uses_docker_when_image_present(tmp_path):
    """When Docker image exists, run_fail_to_pass_with_mode uses the docker path."""
    with patch("experiments.external_bridge.swebench_bridge._docker_image_exists", return_value=True), \
         patch("experiments.external_bridge.swebench_bridge.run_docker_fail_to_pass",
               return_value=(False, "FAILED test_x - AssertionError")) as mock_docker:
        passed, output, classification, mode = run_fail_to_pass_with_mode(
            "pytest-dev__pytest-7168",
            tmp_path,
            ["testing/io/test_saferepr.py::test_simple_repr"],
            local_classification="env_blocked",
            env_image_key="sweb.env.py.x86_64.5d1fda9d55d65d8a4e5bdb:latest",
        )
    assert mode == "docker"
    assert classification == "real_test_failure"
    mock_docker.assert_called_once()


def test_run_fail_to_pass_with_mode_docker_real_failure_feeds_evidence(tmp_path):
    """Docker real_test_failure output must be retained (not suppressed) for evidence."""
    failure_output = "FAILED tests/test_x.py::test_y - AssertionError: expected str got bytes"
    with patch("experiments.external_bridge.swebench_bridge._docker_image_exists", return_value=True), \
         patch("experiments.external_bridge.swebench_bridge.run_docker_fail_to_pass",
               return_value=(False, failure_output)):
        passed, output, classification, mode = run_fail_to_pass_with_mode(
            "test__repo-001",
            tmp_path,
            ["tests/test_x.py::test_y"],
            local_classification="env_blocked",
            env_image_key="sweb.env.py.x86_64.fake:latest",
        )
    assert classification == "real_test_failure"
    assert "AssertionError" in output


def test_retry_log_records_verifier_mode(tmp_path):
    """verifier_mode must be recorded per attempt in retry_log."""
    # Minimal smoke-check: run_fail_to_pass_with_mode returns a 4-tuple with mode field.
    passed, output, classification, mode = run_fail_to_pass_with_mode(
        "test__repo-001",
        tmp_path,
        [],
        local_classification="passed",
    )
    assert mode in ("local", "docker", "verifier_blocked")


# ---------------------------------------------------------------------------
# Semantic hypothesis search helpers
# ---------------------------------------------------------------------------


def test_extract_failure_signature_prefers_failed_test_line():
    output = (
        "FAILED testing/io/test_saferepr.py::test_simple_repr - AssertionError: assert...\n"
        "1 failed in 0.06s"
    )
    assert extract_failure_signature(output).startswith(
        "FAILED testing/io/test_saferepr.py::test_simple_repr"
    )


def test_build_semantic_hypothesis_goals_returns_distinct_strategies():
    goals = build_semantic_hypothesis_goals(
        "Fix saferepr recursion bug",
        "FAILED testing/io/test_saferepr.py::test_simple_repr - AssertionError",
        block_name="repr_instance",
    )
    keys = [key for key, _ in goals]
    assert keys == ["conservative_revert", "edge_case_guard", "dispatch_or_limit"]
    assert len({goal for _, goal in goals}) == 3


def test_build_semantic_hypothesis_goals_mentions_recursion_when_present():
    goals = build_semantic_hypothesis_goals(
        "Fix repr bug",
        "RecursionError: maximum recursion depth exceeded while calling repr()",
        block_name="repr_instance",
    )
    conservative_goal = dict(goals)["conservative_revert"]
    assert "recursion" in conservative_goal.lower()


def test_hypothesis_schema_requires_expected_fields():
    item = _HYPOTHESIS_SCHEMA["properties"]["hypotheses"]["items"]
    assert item["required"] == ["label", "diagnosis", "edit_intent"]


def test_build_structured_hypothesis_goals_uses_structured_output():
    fake_provider = MagicMock()
    fake_provider.generate_structured.return_value.data = {
        "hypotheses": [
            {
                "label": "revert_path",
                "diagnosis": "A delegated repr path is causing recursion.",
                "edit_intent": "Use the simplest direct repr path instead of the delegated one.",
            },
            {
                "label": "limit_guard",
                "diagnosis": "Size-limiting path mishandles exceptional repr behavior.",
                "edit_intent": "Keep repr path but narrow the exceptional fallback handling.",
            },
        ]
    }
    goals = build_structured_hypothesis_goals(
        "Fix saferepr recursion bug",
        "RecursionError while calling repr()",
        "repr_instance",
        "qwen3.5:9b",
        fake_provider,
    )
    assert [key for key, _ in goals] == ["revert_path", "limit_guard"]
    assert "delegated repr path" in goals[0][1]


def test_build_structured_hypothesis_goals_skips_empty_items():
    fake_provider = MagicMock()
    fake_provider.generate_structured.return_value.data = {
        "hypotheses": [
            {"label": "empty", "diagnosis": "", "edit_intent": ""},
            {"label": "guard", "diagnosis": "Edge case bug", "edit_intent": "Add a guard"},
        ]
    }
    goals = build_structured_hypothesis_goals(
        "Fix bug",
        "AssertionError",
        None,
        "qwen3.5:9b",
        fake_provider,
    )
    assert len(goals) == 1
    assert goals[0][0] == "guard"


def test_extract_first_json_object_finds_embedded_json():
    text = "```json\n{\"hypotheses\":[{\"label\":\"h1\",\"diagnosis\":\"d\",\"edit_intent\":\"e\"}]}\n```"
    data = _extract_first_json_object(text)
    assert data is not None
    assert data["hypotheses"][0]["label"] == "h1"


def test_build_tolerant_hypothesis_goals_parses_bug_description_and_fix_strategy():
    with patch("backbonesdk.core.providers.ollama.OllamaProvider") as provider_cls:
        provider = MagicMock()
        provider.generate.return_value.content = (
            '{"hypotheses":[{"label":"h1","bug_description":"A recursive repr path loops",'
            '"fix_strategy":"Use the direct repr path"}]}'
        )
        provider_cls.return_value = provider
        goals = build_tolerant_hypothesis_goals(
            "Fix saferepr recursion",
            "RecursionError in repr()",
            "saferepr",
            "qwen2.5-coder:14b",
        )
    assert len(goals) == 1
    assert goals[0][0] == "h1"
    assert "recursive repr path loops" in goals[0][1]


def test_rank_hypothesis_result_prefers_pass_over_failure():
    passed_rank = rank_hypothesis_result(
        True,
        "passed",
        "1 passed in 0.05s",
        previous_signature="FAILED test_x",
    )
    failed_rank = rank_hypothesis_result(
        False,
        "real_test_failure",
        "FAILED tests/test_x.py::test_x - AssertionError",
        previous_signature="FAILED tests/test_x.py::test_x - AssertionError",
    )
    assert passed_rank > failed_rank


def test_rank_hypothesis_result_prefers_changed_failure_signature():
    same_rank = rank_hypothesis_result(
        False,
        "real_test_failure",
        "FAILED tests/test_x.py::test_x - AssertionError",
        previous_signature="FAILED tests/test_x.py::test_x - AssertionError",
    )
    changed_rank = rank_hypothesis_result(
        False,
        "real_test_failure",
        "FAILED tests/test_y.py::test_y - AssertionError",
        previous_signature="FAILED tests/test_x.py::test_x - AssertionError",
    )
    assert changed_rank > same_rank


def test_run_bridge_verifier_uses_local_when_real_failure(tmp_path):
    test_file = tmp_path / "test_fail.py"
    test_file.write_text("def test_bad():\n    assert 1 == 2\n")
    passed, output, classification, mode = run_bridge_verifier(
        "test__repo-001",
        tmp_path,
        ["test_fail.py::test_bad"],
        env_image_key=None,
    )
    assert passed is False
    assert classification == "real_test_failure"
    assert mode == "local"
