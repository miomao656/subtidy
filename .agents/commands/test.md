# /test

Run the full suite exactly as CI does.

```bash
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

Report: number of tests, failures with the failing assertion, and nothing else. If a test fails,
decide whether the behaviour or the test is wrong **before** editing either.
