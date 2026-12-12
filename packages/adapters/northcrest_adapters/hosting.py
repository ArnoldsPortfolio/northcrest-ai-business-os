"""Hosting targets. Swapping provider is a different class, not a rewrite."""


class BudgetVmHosting:
    """Railway services or a small VPS running Docker. The default for v1."""

    def describe(self) -> dict:
        return {
            "provider": "budget_vm",
            "examples": ["railway", "hetzner", "digitalocean"],
            "database": "neon",
            "database_later": ["aws_rds", "aws_aurora"],
            "monthly_budget_usd": "100-300",
            "deployed": False,
        }


class AwsHosting:
    """Later scale path. Not selected."""

    def describe(self) -> dict:
        return {
            "provider": "aws",
            "compute": ["ecs", "ec2", "firecracker"],
            "database": ["rds", "aurora"],
            "deployed": False,
        }


def hosting_from_env(name: str) -> BudgetVmHosting | AwsHosting:
    if name == "aws":
        return AwsHosting()
    return BudgetVmHosting()
