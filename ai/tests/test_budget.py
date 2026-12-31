from concurrent.futures import ThreadPoolExecutor

from evals.run import Budget


def spend(limit: float, cost: float, cases: int) -> int:
    budget = Budget(limit)

    def run(_) -> bool:
        if not budget.reserve():
            return False
        budget.settle(cost)
        return True

    with ThreadPoolExecutor(6) as workers:
        return sum(workers.map(run, range(cases)))


def test_cheap_cases_all_run():
    assert spend(limit=3, cost=0.12, cases=20) == 20


def test_never_spends_more_than_the_limit():
    assert spend(limit=1, cost=0.25, cases=20) == 4
