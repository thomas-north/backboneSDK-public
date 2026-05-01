from enum import Enum


class WorkflowType(str, Enum):
    code_patch = "code_patch"


class PhaseLabel(str, Enum):
    plan = "plan"
    work = "work"
    review = "review"
    verification = "verification"


class ApprovalStatus(str, Enum):
    approved = "approved"
    rejected = "rejected"
    conditional = "conditional"


class VerificationStatus(str, Enum):
    passed = "passed"
    failed = "failed"
    escalate = "escalate"


class RunResult(str, Enum):
    success = "success"
    failure = "failure"
    escalated = "escalated"


class PhaseRole(str, Enum):
    """Model role within a workflow phase. Used as key for model selection."""
    writer = "writer"
    compactor = "compactor"
    reviewer = "reviewer"
    verifier = "verifier"
    planner = "planner"
