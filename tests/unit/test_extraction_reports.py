from backbonesdk.core.extraction_reports import (
    ExtractionAxis,
    ExtractionMatrix,
    WorkerStatus,
    WorkerStatusReport,
    record_attempt_on_matrix,
)


def test_worker_status_report_renders_markdown():
    report = WorkerStatusReport(
        worker_id="worker-1",
        role="path-scout",
        status=WorkerStatus.in_progress,
        lane="imports",
        assigned_scope=["src/core.py"],
        findings=["import chain identified"],
        blockers=["waiting on verifier output"],
        next_actions=["scan sibling modules"],
        evidence_paths=["src/core.py"],
    )

    rendered = report.to_markdown()
    assert "# Worker Report: worker-1" in rendered
    assert "- status: in_progress" in rendered
    assert "import chain identified" in rendered


def test_extraction_matrix_tracks_open_axes_and_renders_summary():
    matrix = ExtractionMatrix(
        task_id="extract-1",
        objective="trace failing extraction lanes",
        axes=[
            ExtractionAxis(
                axis_id="imports",
                question="Which imports constrain the fix?",
                scope_paths=["src/core.py"],
                status=WorkerStatus.completed,
                findings=["core imports parser"],
                confidence=0.9,
            ),
            ExtractionAxis(
                axis_id="verification",
                question="Which verifier checks are failing?",
                scope_paths=["tests/test_core.py"],
                status=WorkerStatus.blocked,
                next_actions=["wait for latest run log"],
                confidence=0.2,
            ),
        ],
        reports=[
            WorkerStatusReport(
                worker_id="worker-1",
                role="path-scout",
                status=WorkerStatus.completed,
                lane="imports",
            )
        ],
    )

    open_axes = matrix.open_axes()
    assert len(open_axes) == 1
    assert open_axes[0].axis_id == "verification"

    rendered = matrix.to_markdown()
    assert "# Extraction Matrix: extract-1" in rendered
    assert "status=blocked" in rendered
    assert "worker-1" in rendered


# ---------------------------------------------------------------------------
# record_attempt_on_matrix
# ---------------------------------------------------------------------------

def _make_single_axis_matrix(axis_id: str = "test::test_foo") -> ExtractionMatrix:
    return ExtractionMatrix(
        task_id="t-001",
        objective="Fix the bug so test_foo passes.",
        axes=[
            ExtractionAxis(
                axis_id=axis_id,
                question="Does test_foo pass after patch?",
                scope_paths=["src/foo.py"],
                status=WorkerStatus.pending,
            )
        ],
    )


def test_record_attempt_passed_marks_axes_completed():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix,
        "attempt_1_initial",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=True,
        classification="passed",
        failure_signature="",
    )
    assert matrix.axes[0].status == WorkerStatus.completed
    assert matrix.axes[0].confidence == 1.0


def test_record_attempt_passed_appends_completed_report():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1_initial",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=True,
        classification="passed",
    )
    assert len(matrix.reports) == 1
    assert matrix.reports[0].status == WorkerStatus.completed
    assert matrix.reports[0].lane == "initial_workflow"


def test_record_attempt_real_test_failure_marks_axes_in_progress():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1_initial",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="real_test_failure",
        failure_signature="FAILED tests/test_foo.py::test_foo",
    )
    assert matrix.axes[0].status == WorkerStatus.in_progress
    assert "FAILED tests/test_foo.py::test_foo" in matrix.axes[0].findings


def test_record_attempt_env_blocked_marks_pending_axes_blocked():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1_initial",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="env_blocked",
    )
    assert matrix.axes[0].status == WorkerStatus.blocked


def test_record_attempt_env_blocked_does_not_downgrade_in_progress_axes():
    """An axis already in_progress (has real signal) must not be downgraded to blocked."""
    matrix = _make_single_axis_matrix()
    # First attempt: real test failure → in_progress
    record_attempt_on_matrix(
        matrix, "attempt_1",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="real_test_failure",
        failure_signature="FAILED test_foo",
    )
    assert matrix.axes[0].status == WorkerStatus.in_progress

    # Second attempt: env blocked → must NOT downgrade the axis
    record_attempt_on_matrix(
        matrix, "attempt_2",
        strategy="retry",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="env_blocked",
    )
    assert matrix.axes[0].status == WorkerStatus.in_progress


def test_record_attempt_does_not_downgrade_completed_axes():
    matrix = _make_single_axis_matrix()
    # First pass
    record_attempt_on_matrix(
        matrix, "attempt_1",
        strategy="initial",
        assigned_scope=["src/foo.py"],
        passed=True,
        classification="passed",
    )
    assert matrix.axes[0].status == WorkerStatus.completed

    # Second attempt fails — completed must stay completed
    record_attempt_on_matrix(
        matrix, "attempt_2",
        strategy="retry",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="real_test_failure",
        failure_signature="FAILED test_foo",
    )
    assert matrix.axes[0].status == WorkerStatus.completed


def test_record_attempt_accumulates_multiple_reports():
    matrix = _make_single_axis_matrix()
    for i in range(3):
        record_attempt_on_matrix(
            matrix, f"attempt_{i + 1}",
            strategy=f"strategy_{i}",
            assigned_scope=["src/foo.py"],
            passed=False,
            classification="real_test_failure",
            failure_signature=f"FAILED test_{i}",
        )
    assert len(matrix.reports) == 3
    assert [r.lane for r in matrix.reports] == ["strategy_0", "strategy_1", "strategy_2"]


def test_open_axes_returns_only_non_completed():
    matrix = ExtractionMatrix(
        task_id="t-002",
        objective="fix multiple tests",
        axes=[
            ExtractionAxis(axis_id="test_a", question="a?", status=WorkerStatus.completed, confidence=1.0),
            ExtractionAxis(axis_id="test_b", question="b?", status=WorkerStatus.in_progress),
            ExtractionAxis(axis_id="test_c", question="c?", status=WorkerStatus.pending),
        ],
    )
    open_ids = [ax.axis_id for ax in matrix.open_axes()]
    assert "test_a" not in open_ids
    assert "test_b" in open_ids
    assert "test_c" in open_ids


def test_open_axes_empty_when_all_completed():
    matrix = ExtractionMatrix(
        task_id="t-003",
        objective="all done",
        axes=[
            ExtractionAxis(axis_id="t1", question="?", status=WorkerStatus.completed, confidence=1.0),
            ExtractionAxis(axis_id="t2", question="?", status=WorkerStatus.completed, confidence=1.0),
        ],
    )
    assert matrix.open_axes() == []


def test_matrix_markdown_includes_reports_and_axes():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1_initial",
        strategy="initial_workflow",
        assigned_scope=["src/foo.py"],
        passed=False,
        classification="real_test_failure",
        failure_signature="FAILED test_foo",
    )
    md = matrix.to_markdown()
    assert "# Extraction Matrix: t-001" in md
    assert "in_progress" in md
    assert "attempt_1_initial" in md
    assert "initial_workflow" in md


def test_record_attempt_worker_report_has_correct_assigned_scope():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1",
        strategy="conservative_revert",
        assigned_scope=["src/_pytest/_io/saferepr.py"],
        passed=False,
        classification="real_test_failure",
        failure_signature="FAILED test_simple_repr",
    )
    report = matrix.reports[0]
    assert "src/_pytest/_io/saferepr.py" in report.assigned_scope
    assert "src/_pytest/_io/saferepr.py" in report.evidence_paths


def test_record_attempt_no_scope_defaults_to_empty():
    matrix = _make_single_axis_matrix()
    record_attempt_on_matrix(
        matrix, "attempt_1",
        passed=False,
        classification="env_blocked",
    )
    assert matrix.reports[0].assigned_scope == []
