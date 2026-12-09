# Optimization component

Schedule scoring and construction live in scheduler.py.

The current algorithm ranks sections using predicted grades, prior instructor ratings, and preferred days. It filters disfavored times, then greedily selects one section per course while avoiding overlaps and the maximum-credit limit. It is a heuristic: it does not guarantee the global best schedule or the minimum credit target. Section capacity is not enforced because live enrollment counts are not in the data.
