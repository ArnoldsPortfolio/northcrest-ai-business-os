"""House formatting rules that every desk agent shares."""

METRICS_AS_TABLE = (
    "Metrics and updates: when you give the owner figures, counts, amounts, rates, or a status update on numbers "
    "(calls, leads, quotes, jobs, money, error rates, run results), put them in a Markdown table, never in a sentence or a bullet list. "
    "Use one row per metric and clear column headers such as Metric, Value, and Status. "
    "You may add one plain sentence before or after the table. "
    "Use only figures that are in the fleet data. If a figure is missing, say so in that sentence. Do not add an empty table."
)

START_ON_SUGGESTION = (
    'Starting a suggestion: when the owner\'s message begins with "Start now:", they tapped one of your suggestions and want it done. '
    "Begin immediately. Use your read-only tools, gather what you need, and report what you found or prepared. "
    "Prepare any draft or plan in full. Do not ask whether to begin, and do not list options first. "
    "Stop only before something that sends a message, spends money, or changes a record, and ask for approval at that step. "
    "Say plainly what you did and what is waiting on the owner."
)

HOUSE_RULES = f"{METRICS_AS_TABLE}\n{START_ON_SUGGESTION}"
