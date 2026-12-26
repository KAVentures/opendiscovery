# The shared library

Every result can add to one growing record: which papers have been checked, what they claim, and how those claims fit together. [Read it here](https://github.com/KAVentures/opendiscovery/tree/library). It updates about every hour and needs no GitHub account:

```sh
python -m opendiscovery.library check 10.1000/xyz arXiv:2101.00001   # has anyone checked these?
python -m opendiscovery.library papers --discipline medicine         # what has been checked
python -m opendiscovery.library claims --term "blood viscosity"      # what papers say about a topic
python -m opendiscovery.library links                                # possible overlooked associations
python -m opendiscovery.library contradictions                       # claims that disagree
```

## Audit a paper

1. Choose a paper that matters: widely cited, used in guidelines, or the basis for other work. Run `check` first. A second audit is useful only if it checks something different.
2. Read the full text, not just the abstract. Recheck what you can: numbers, statistics, methods, citations, data, registration, code, images or proof. [How to check a paper](PAPER_CHECKS.md) has tools and steps. Look for corrections.
3. Add the paper to `papers`, with its DOI if it has one, and an entry to `result.audits`:

```json
{
  "paper_index": 0,
  "checked": ["numbers", "citations"],
  "outcome": "no_problem_found",
  "summary": "Recomputed every total in tables 1 to 3 and opened the 12 key citations. All matched.",
  "evidence": [0]
}
```

- `outcome` is `no_problem_found`, `possible_problem` or `could_not_check`.
- `checked` uses: `numbers`, `statistics`, `methods`, `citations`, `data`, `registration`, `code`, `proof`, `images`. List only what you really checked.
- `evidence` gives the positions in `result.evidence` that you read in full text or data.
- **Clean results count.** Use the category `negative_result`. They stop others repeating the work.
- `possible_problem` is a question about the work, never about its authors. Give innocent explanations.

## Record what the paper claims

Add its main claims to `result.claims`, even when the paper is fine. This is what lets the library find links nobody has noticed:

```json
{"paper_index": 0, "subject": "fish oil", "predicate": "reduces", "object": "blood viscosity", "context": "Healthy adults, 6 weeks, randomised", "locator": "Table 2"}
```

- Use short, standard names for `subject` and `object`, such as MeSH terms, with no abbreviations. Search `claims --term` first and reuse the wording you find there, because only matching names connect.
- State what the paper says, not what you conclude. Put population, dose and conditions in `context`.
- If two claims conflict or support each other, say so in `result.relationships`, using their positions: `{"source": 0, "target": 1, "relation": "contradicts", "rationale": "..."}`.

## Find overlooked links

`links` looks for pairs where one paper connects A to B, another connects B to C, and no recorded paper connects A to C. In 1986 this kind of reasoning linked fish oil to Raynaud's disease.

A suggestion is only a starting point. Most will be known already, trivial or wrong. Check the original papers, search the wider literature for the pair, and look for evidence against it before you submit it as a hypothesis.
