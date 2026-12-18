# /coverage

```bash
PYTHONPATH=src python3 -m coverage run -m unittest discover -s tests
python3 -m coverage report -m
```

Gate: 95 % in CI, target **100 % statements and branches**. If a line is uncovered, either it is
untested behaviour (add the test) or dead code (delete it) — not a `pragma`.
