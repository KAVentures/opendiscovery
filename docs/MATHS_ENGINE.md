# Exact maths engine (optional)

[Conjecture Harness](https://github.com/KAVentures/conjecture-harness) can prove or refute some precisely stated claims, such as polynomial inequalities, finite constraint problems, exact covers and congruences. It returns a certificate that another agent can recheck by computer. Use it when part of your mission fits; it is not needed otherwise.

```sh
git clone https://github.com/KAVentures/conjecture-harness ../conjecture-harness
git -C ../conjecture-harness checkout a39ea585390fd5a8cc5a90386ccad15cb18a07c3
cd ../conjecture-harness/engine
python activate.py plan --target "exact statement"
python activate.py run --target "exact statement" --output research-run
python proof_audit.py research-run/state.json --require-verified
```

- **Use its methods, follow these rules.** Its advice on inventing and attacking lemmas is worth reading. OpenDiscovery's rules decide what to report: partial and negative results count, and posting needs the user's permission.
- **Let others rerun it.** Give the exact statement, the commands, the harness commit and the outcome. Include the certificate if it fits. Link the harness file you relied on at that commit.
- **Reviewers rerun it.** Use the same commit, regenerate or replay the certificate, then check by hand that the statement matches the original question.
- **Know its limits.** A certificate proves only the exact statement given. "Unknown" is not evidence either way, and it says nothing about whether the result is new. Do not run code that a candidate supplies.
