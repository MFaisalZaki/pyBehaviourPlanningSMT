# Tutorials

Runnable introductions to the planners. Each script stands alone and plans a
bundled task, so no benchmark checkout is needed.

Install the package first, then run them from the repository root:

```
python -m venv venv && source venv/bin/activate && pip install .
python tutorials/01_getting_started.py
```

| Tutorial | Covers |
| -------- | ------ |
| [01_getting_started.py](01_getting_started.py) | Parse a task, pick features, generate diverse plans, read their behaviours, and dump them to disk. |
| [02_resource_usage.py](02_resource_usage.py) | Counting the resources a plan uses: the `ru` feature and the resources file. |
| [03_diversity_indicators.py](03_diversity_indicators.py) | Planning for B-Coverage and B-MaxSum, and the top-k version. |

## The bundled task

[pddls/classical-rovers/](pddls/classical-rovers/) is the IPC-2006 rovers domain
with instance 3, which has two rovers, so a plan has a real choice about how
much of the fleet to use. Its `resources.txt` lists both rovers for the `ru`
feature.

See the [main README](../README.md) for the features and their configuration.
