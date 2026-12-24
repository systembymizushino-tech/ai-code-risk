# Answers

Study notes written by Claude. The numbers come from `results/report.json` and `results/exercises.json`. Try each question in
`NOTES.md` yourself before reading its answer.

## Questions

**1. Why does each program run in its own process?**
`exec` in the main program would give unknown code the same powers as our program. An endless loop would freeze it,
`os._exit` would close it, and the code could change our variables or files. A separate process can be limited (time,
memory, files, network) and killed without hurting anything else.

**2. Why is `_Timeout` a BaseException?**
Many programs contain `except Exception:`. If the timeout were an Exception, such a program could catch it and carry on
running forever. `except Exception` does not catch a BaseException. A bare `except:` still can, so there is a second
safety net: the parent kills the whole process after a fixed time.

**3. Why are there two hashes per value?**
Computers store decimals with tiny errors: 0.1 + 0.2 is 0.30000000000000004. So values are rounded before they are
hashed. But two almost equal values can sit on either side of a rounding edge and round differently. The second hash moves
the value slightly first, so a tiny error cannot change both. Values count as equal if either hash matches.

**4. Why must the new inputs not use the strict tests or the reference solution?**
The strict tests decide the right answer (the label). If the features used them too, the model would see part of the answer
while training. This is called **data leakage**. The score would look great and mean nothing, because a real user has no
strict tests or reference solution.

**5. Why split by problem?**
Solutions to one problem are very alike. With a random split, the model trains on some solutions to a problem and is tested
on others to the *same* problem. It can then learn "this problem is usually answered wrongly" instead of learning what
risky code looks like. I measured the difference:

| Model | Random split AUC | Split by problem AUC |
|---|---|---|
| Gradient boosting | **0.931** | **0.711** |
| Logistic regression | 0.806 | 0.745 |

With the unfair split, boosting looks excellent. With the fair one, it is worse than the simple model. This is the best story in
the project for an interview.

**6. Why resample whole problems for the intervals?**
There are 11,633 solutions but only 155 problems, and solutions to one problem rise and fall together. Resampling single
solutions would pretend that we have 11,633 independent facts, and the intervals would be far too narrow. Resampling
problems gives honest, wider ones.

**7. AUC or average precision?**
- **AUC:** pick one wrong and one right solution at random. How often does the wrong one get the higher risk? 0.5 is
  guessing. It cares about the whole list equally.
- **Average precision:** go down the list from the riskiest. How many of the ones you meet are really wrong? It cares most
  about the top. Guessing gives 0.137 here, the share of wrong solutions.

The model improved the *top* of the list clearly (0.276 to 0.457), but not the order of the middle and bottom, so AUC barely
moved (0.728 to 0.745, and the interval includes no change). For a reviewer who only has time for the riskiest few, the
top matters most.

**8. Why can solutions that all agree still be wrong?**
AI models learn from similar code, so they repeat the same mistakes. Example: `is_leap(year)` as `year % 4 == 0`. If every
solution forgets that 1900 is not a leap year, they all agree and are all wrong. In the study, 41% of wrong solutions (with at
least five others to compare) behaved like at least half of the others.

**9. Why is "look_at" more useful than the percentage?**
It shows the new input on which the most other solutions disagree with this one. A percentage only says "be careful". The
input lets you work out the right answer yourself, find the bug, and add it to your tests.

**10. Why a queue and a worker?**
A check can take many seconds. Inside the request, the browser would wait and a few users could block the server. With a
queue, the request returns an id at once and one worker does the jobs in order. The queue is in a database, so waiting jobs
survive a restart.

## Exercises

### Remove one group of features

Average precision of the logistic model, on problems it has not seen:

| Features | Average precision | Change (95% interval) |
|---|---|---|
| All | 0.457 | |
| Without disagreement | 0.352 | **-0.158 to -0.045** |
| Without code shape | 0.381 | -0.143 to +0.004 |
| Without errors and slowness | 0.395 | -0.133 to +0.012 |
| Without untested lines | 0.458 | -0.014 to +0.013 |

Disagreement is the only group whose removal clearly hurts. Code shape and slowness probably help, but their intervals
just include zero. The untested lines add nothing, which was a surprise: it seemed an obvious warning sign.

### Add a feature

I added **relative length**: how long a solution is compared with the usual length for that problem and AI model. The idea was
that unusually short solutions may skip special cases. It did not help: 0.457 became 0.452. So it is not in the model.
A failed idea that was tested properly is still a result.

### Three solutions, one wrong

Problem: `is_leap(year)`. Solution 2 is wrong because it only checks `year % 4 == 0`.

| Tests given | Right (rule) | **Wrong** | Right (calendar) |
|---|---|---|---|
| 2024 and 2023 | 14% | **12%** | 16% |
| 1996 and 1901 | 37% | **66%** | 42% |

**With the first tests it failed completely:** the wrong solution got the *lowest* risk. The new inputs are small changes of the
tests, and starting from 2023 and 2024 they never showed the difference. With the second tests, one new input was 3800,
which is not a leap year, and the checker found the wrong solution.

When I gave it three solutions with the same mistake, all three got 10% to 16%. That is question 8 in practice.

**The lesson:** a low risk does not mean the code is right. The tool is only as good as its new inputs, and better ones are the
most useful next step.
