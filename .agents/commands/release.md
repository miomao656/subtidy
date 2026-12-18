# /release X.Y.Z

Follow `.agents/skills/release/SKILL.md`:

1. confirm green CI and matching docs;
2. bump `pyproject.toml` + `src/subtidy/__init__.py`;
3. run the tests and the coverage gate locally;
4. commit `release: X.Y.Z — <one line>`, tag `vX.Y.Z`, push both;
5. create the GitHub release; `publish.yml` uploads to PyPI.

Report the tag, the CI run on it, and whether the publish job succeeded.
