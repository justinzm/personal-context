## Summary

<!-- Briefly describe what this PR changes and why. -->

## Checklist

- [ ] Core runtime uses **only the Python 3.11+ standard library** (zero new third-party runtime dependencies).
- [ ] All tests use **100% synthetic fixtures** (zero personal paths, real chat transcripts, or private vault files).
- [ ] Preserves metadata-first scope checks, read-only SQLite access (`?mode=ro`), and monotonic deletion/exclusion invariants.
- [ ] `python -m unittest discover -s tests -v` passes locally.
