"""Postgres row for one agent's personality. Tenant id is app_tenant(), never a parameter."""

from psycopg import Connection

_COLUMNS = (
    "name",
    "role_summary",
    "tone_traits",
    "formality",
    "verbosity",
    "energy",
    "greeting",
    "do_list",
    "dont_list",
    "escalation_style",
    "sample_lines",
)


class PostgresPersonality:
    def __init__(self, conn: Connection) -> None:
        self._conn = conn

    def read(self, agent_key: str) -> dict | None:
        row = self._conn.execute(
            f"""
            SELECT {", ".join(_COLUMNS)}
            FROM agent_personalities
            WHERE agent_key = %(agent_key)s
            """,
            {"agent_key": agent_key},
        ).fetchone()
        if row is None:
            return None
        return _profile(row)

    def save(self, agent_key: str, profile: dict) -> dict:
        params = {"agent_key": agent_key, **{column: profile[column] for column in _COLUMNS}}
        self._conn.execute(
            """
            INSERT INTO agent_personalities (
              tenant_id, agent_key, name, role_summary, tone_traits, formality, verbosity, energy,
              greeting, do_list, dont_list, escalation_style, sample_lines
            )
            VALUES (
              app_tenant(), %(agent_key)s, %(name)s, %(role_summary)s, %(tone_traits)s, %(formality)s,
              %(verbosity)s, %(energy)s, %(greeting)s, %(do_list)s, %(dont_list)s, %(escalation_style)s,
              %(sample_lines)s
            )
            ON CONFLICT (tenant_id, agent_key) DO UPDATE SET
              name = EXCLUDED.name,
              role_summary = EXCLUDED.role_summary,
              tone_traits = EXCLUDED.tone_traits,
              formality = EXCLUDED.formality,
              verbosity = EXCLUDED.verbosity,
              energy = EXCLUDED.energy,
              greeting = EXCLUDED.greeting,
              do_list = EXCLUDED.do_list,
              dont_list = EXCLUDED.dont_list,
              escalation_style = EXCLUDED.escalation_style,
              sample_lines = EXCLUDED.sample_lines
            """,
            params,
        )
        saved = self.read(agent_key)
        if saved is None:
            raise RuntimeError("personality row missing after save")
        return saved


def _profile(row: dict) -> dict:
    profile = {column: row[column] for column in _COLUMNS}
    profile["tone_traits"] = list(profile["tone_traits"])
    profile["do_list"] = list(profile["do_list"])
    profile["dont_list"] = list(profile["dont_list"])
    profile["sample_lines"] = list(profile["sample_lines"])
    profile["formality"] = int(profile["formality"])
    profile["verbosity"] = int(profile["verbosity"])
    profile["energy"] = int(profile["energy"])
    return profile
