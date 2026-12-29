"""The daily limit on AI spending.

Before each AI call the most it could cost is checked against what is left for the day, so the
limit is never passed. The total is kept in a file, so restarting the program doesn't reset it.
The amounts are this program's own estimate, not the AWS bill.
"""
import threading
from pathlib import Path

from product_intelligence import config, store


class BudgetExceededError(Exception):
    """The next AI call could take today's spending over the limit."""


class DailyBudget:
    def __init__(self, path: Path | None = None):
        self._path = path
        self._lock = threading.Lock()

    def _file(self) -> Path:
        return self._path or config.STORE / "spending.json"

    def today(self) -> dict:
        fresh = {"day": store.today().isoformat(), "spent": 0.0, "calls": 0, "by_agent": {}}
        try:
            saved = store.read(self._file(), fresh)
        except ValueError:
            raise BudgetExceededError(
                f"{self._file()} is damaged, so today's spending is unknown. "
                "AI calls are stopped. Delete the file to start again.") from None
        return saved if saved["day"] == fresh["day"] else fresh

    def check(self, could_cost: float = 0.0) -> None:
        limit, day = config.DAILY_COST_BUDGET_USD, self.today()
        if day["spent"] + could_cost > limit or limit <= 0:
            raise BudgetExceededError(
                f"Daily AI budget of ${limit:.2f} reached: ${day['spent']:.4f} spent in "
                f"{day['calls']} calls today, and the next call could cost ${could_cost:.4f}. "
                "It starts again at midnight UTC.")

    def record(self, cost: float, agent: str = "unknown") -> None:
        with self._lock:
            day = self.today()
            day["spent"] = round(day["spent"] + cost, 8)
            day["calls"] += 1
            day["by_agent"][agent] = round(day["by_agent"].get(agent, 0.0) + cost, 8)
            store.write(self._file(), day)


daily_budget = DailyBudget()
