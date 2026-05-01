"""SWE-bench Lite bridge preflight check.

Reports readiness for an official single-instance evaluation run:
  - whether Docker daemon is accessible
  - whether swebench is installed
  - whether the prediction artifact exists and is non-empty
  - the exact official harness command to run next

Usage:
    python experiments/external_bridge/preflight.py \
        --instance-id psf__requests-3362 \
        --predictions-path /tmp/backbone-swebench-requests-3362.jsonl
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path


def _check_docker() -> tuple[bool, str]:
    if not shutil.which("docker"):
        return False, "docker binary not found in PATH"
    try:
        result = subprocess.run(
            ["docker", "info"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode == 0:
            return True, "Docker daemon is running"
        return False, f"docker info failed (exit {result.returncode}): {result.stderr.strip()[:120]}"
    except subprocess.TimeoutExpired:
        return False, "docker info timed out — daemon may be starting"
    except Exception as e:
        return False, f"docker check error: {e}"


def _check_swebench() -> tuple[bool, str]:
    try:
        import swebench  # noqa: F401

        return True, f"swebench {swebench.__version__} installed"
    except ImportError:
        return False, "swebench not installed — run: pip install swebench"


def _check_artifact(predictions_path: Path) -> tuple[bool, str, bool]:
    """Returns (exists, message, patch_non_empty)."""
    if not predictions_path.exists():
        return False, f"artifact not found: {predictions_path}", False
    try:
        content = predictions_path.read_text().strip()
        if not content:
            return True, "artifact exists but is empty", False
        data = json.loads(content.splitlines()[0])
        patch = data.get("model_patch", "")
        if patch:
            lines = patch.count("\n")
            return True, f"artifact exists, patch non-empty ({lines} lines)", True
        return True, "artifact exists but model_patch is empty string", False
    except Exception as e:
        return True, f"artifact exists but parse error: {e}", False


def _check_instance_verified(instance_id: str) -> tuple[bool, str]:
    try:
        sys.path.insert(0, str(Path(__file__).parent.parent.parent))
        from experiments.external_bridge.swebench_bridge import load_verified_instance

        inst = load_verified_instance(instance_id)
        return True, (
            f"instance verified in live dataset — "
            f"repo={inst.repo} commit={inst.base_commit[:12]} "
            f"fail_to_pass={inst.fail_to_pass}"
        )
    except KeyError:
        return False, f"instance '{instance_id}' not found in live SWE-bench Lite dataset"
    except Exception as e:
        return False, f"dataset check error: {e}"


def _harness_command(instance_id: str, predictions_path: Path, run_id: str) -> str:
    return (
        f"python -m swebench.harness.run_evaluation \\\n"
        f"  --dataset_name SWE-bench/SWE-bench_Lite \\\n"
        f"  --predictions_path {predictions_path} \\\n"
        f"  --instance_ids {instance_id} \\\n"
        f"  --run_id {run_id} \\\n"
        f"  --max_workers 1 \\\n"
        f"  --namespace ''"
    )


def run_preflight(instance_id: str, predictions_path: Path, run_id: str) -> int:
    checks: list[tuple[str, bool, str]] = []

    ok, msg = _check_docker()
    checks.append(("Docker daemon", ok, msg))

    ok, msg = _check_swebench()
    checks.append(("swebench installed", ok, msg))

    ok, msg = _check_instance_verified(instance_id)
    checks.append(("Instance verified in dataset", ok, msg))

    art_ok, art_msg, patch_non_empty = _check_artifact(predictions_path)
    checks.append(("Prediction artifact", art_ok, art_msg))
    checks.append(("Patch non-empty", patch_non_empty, "patch has content" if patch_non_empty else "patch is empty — bridge run needed before evaluation"))

    print("\n=== SWE-bench Lite Bridge Preflight ===\n")
    all_ok = True
    for label, ok, msg in checks:
        status = "OK  " if ok else "FAIL"
        print(f"  [{status}] {label}: {msg}")
        if not ok:
            all_ok = False

    print(f"\nInstance: {instance_id}")
    print(f"Predictions path: {predictions_path}")
    print(f"\nOfficial harness command:\n")
    print("  " + _harness_command(instance_id, predictions_path, run_id).replace("\n", "\n  "))

    print()
    if all_ok:
        print("All checks passed. Ready to run official evaluation.")
    else:
        blockers = [label for label, ok, _ in checks if not ok]
        print(f"Blocked on: {', '.join(blockers)}")
    print()
    return 0 if all_ok else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SWE-bench Lite bridge preflight check")
    parser.add_argument("--instance-id", default="psf__requests-3362")
    parser.add_argument("--predictions-path", default="/tmp/backbone-swebench-requests-3362.jsonl")
    parser.add_argument("--run-id", default="backbone-swebench-lite-requests-3362")
    args = parser.parse_args(argv)
    return run_preflight(
        instance_id=args.instance_id,
        predictions_path=Path(args.predictions_path),
        run_id=args.run_id,
    )


if __name__ == "__main__":
    raise SystemExit(main())
