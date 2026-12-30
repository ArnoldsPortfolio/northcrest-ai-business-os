"""The PR size guide counts feature areas, not tests or docs, and only ever warns."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "scripts"))
import pr_size_check as size  # noqa: E402


def test_a_normal_feature_with_tests_docs_and_migration_passes():
    paths = [
        "packages/assistant/northcrest_assistant/approval_policy.py",
        "packages/adapters/northcrest_adapters/approval_rules.py",
        "apps/api/northcrest_api/assistant_routes.py",
        "apps/admin-web/features/approvals/view.ts",
        "apps/admin-web/features/approvals/__tests__/view.test.ts",
        "apps/admin-web/app/(desk)/approvals/page.tsx",
        "alembic/versions/0077_approval_rules.py",
        "tests/test_human_approvals.py",
        "docs/agents/human-approval.md",
        "AGENTS.md",
    ]
    assert size.units(paths) == {
        "packages/assistant",
        "packages/adapters",
        "apps/api",
        "apps/admin-web/features/approvals",
        "apps/admin-web/app/(desk)/approvals",
    }
    assert size.message(paths) == ""


def test_many_unrelated_areas_get_a_warning():
    paths = [f"packages/area{i}/x.py" for i in range(8)]
    assert "Consider splitting" in size.message(paths)


def test_a_huge_file_count_gets_a_warning_but_tests_and_docs_do_not_count():
    assert size.message([f"packages/one/f{i}.py" for i in range(45)])
    assert size.message([f"tests/t{i}.py" for i in range(80)] + [f"docs/d{i}.md" for i in range(80)]) == ""
