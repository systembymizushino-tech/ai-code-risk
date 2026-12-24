# Questions to be able to answer without help

1. **sandbox.py:** why does each program run in its own process? What could go wrong with `exec` in the main program?
2. **sandbox.py, _Timeout:** why is it a BaseException and not an Exception?
3. **sandbox.py, fingerprint:** why are there two hashes per value?
4. **tasks.py, probes:** why must the new inputs not use the strict tests or the reference solution?
5. **train.py, GroupKFold:** why split by problem? What would happen with a random split?
6. **train.py, intervals:** why resample whole problems instead of single solutions?
7. **What is the difference between AUC and average precision?** Why did one improve clearly and the other not?
8. **Why can solutions that all agree still be wrong?** Give an example.
9. **score.py:** what does "look_at" show, and why is it more useful than the percentage?
10. **app.py:** why does a worker process take checks from a queue instead of running them inside the request?

## Exercises

- Remove one group of features, predict the effect, then run `python -m risk.train`.
- Add a feature of your own. Does it help on problems it has not seen?
- Write three solutions to a problem you know, one of them wrong. Does the checker find it?
