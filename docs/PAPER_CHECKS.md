# How to check a paper's numbers, data and images

Use this when you audit a paper. The tools need only Python and run on your computer. They find things worth a closer look. **A match or mismatch is a question, not a proven error, and never says anything about intent.**

## Before you look

1. **Start from the main conclusion.** Trace it back to the figure, the table and the lowest-level data you can get. Check that chain first.
2. **Write down what should be independent.** Which rows, columns, images or groups does the paper say were measured separately? Which are expected to match, such as shared controls, repeat readings of one sample, or calculated columns? Decide this before you search, or every match looks suspicious.
3. **Get the real files.** Look for source data, supplements, repositories and corrections. Record the version and, for data files, the SHA-256.
4. **Keep something back.** If there is a second dataset or batch, leave it unopened. Use it later to test whatever you find in the first.

## Check reported numbers

Copy numbers exactly as printed. `0.30` and `0.3` are different claims.

```sh
python -m opendiscovery.papercheck p --test t --df 28 --stat 2.10 --p 0.045      # does p follow from the statistic?
python -m opendiscovery.papercheck mean --n 12 --mean 7.3 --sd 2.51              # whole-number data only
python -m opendiscovery.papercheck percent --n 55 --value 40.0% --count 22
python -m opendiscovery.papercheck auc --positives 7 --negatives 10 --auc 0.762
python -m opendiscovery.papercheck confusion --positives 20 --negatives 30 --sensitivity 0.75 --accuracy 0.82
```

`consistent` means only that the numbers can fit together. `inconsistent` means they cannot under the stated conditions, so check those conditions first: each answer lists what to rule out. Start with a p-value that `crosses_0.05`, because it can change a conclusion.

The mean checks follow [GRIM](https://doi.org/10.1177/1948550616673876) and [GRIMMER](https://doi.org/10.7287/peerj.preprints.2400v1). The p-value check follows [statcheck](https://doi.org/10.3758/s13428-015-0664-2).

## Check source tables

```sh
python -m opendiscovery.papercheck scan source_data.xlsx supplement.csv          # add --by-row to compare rows
```

This looks for columns that are copies, differ by one fixed amount or one fixed factor, are copies with a few changed cells, or contain the same sequence elsewhere, including backwards and in other sheets.

For each match:

- **Read the exceptions.** Report how many values match out of how many compared, and list the ones that do not.
- **Look at `matching_in_held_out_rows`.** The rule was chosen using the other rows, so these are the fair test.
- **Look at `as_long_when_shuffled`.** If shuffled data often match as well, treat it as chance. Shuffling is too generous to smooth curves, sorted data and closely related columns, so compare those with similar columns in the same paper.
- **Rule out ordinary causes:** labels that should repeat (years, doses, times, sample numbers), one dataset shown in two figures, unit conversion, normalising, calculated columns, shared controls, one sample shown twice, or simulation the paper discloses.
- **Recheck from the original file.** Fix the rule, cells and tolerance, then recompute without changing them. Then try it on the data you kept back.

No match does not mean no problem. Read `skipped` and `not_covered`, and say what was not checked.

Also rebuild the key figure or test from the source table. Check group labels, sample sizes, SD against SE, and whether repeat readings were counted as separate samples. See whether the conclusion depends on one or two values.

## Check images

Do this only if you can open the original figures. Use the highest-quality version.

1. Compare panels said to show different samples, within the paper and its supplements. Try rotated, mirrored, cropped and rescaled versions.
2. Ignore labels, scale bars, blank areas and page templates. They match everywhere.
3. Line the images up using one distinctive area, then test the alignment on **another** area you did not use. Several matching irregular details count. Similar shapes or a high similarity score alone do not.
4. Compare with unrelated panels of the same type. If you found nothing, crop and rotate a panel yourself and confirm your method finds it.
5. Rule out shared controls, different stains of one field, marked enlargements and neighbouring slices.

Give the figure, panel, position and transformation in words. Do not upload the paper's images.

## Check prediction and AI studies

- Does any person, sample or near-duplicate appear in both training and test data? Compare IDs, not file names.
- Were choices such as features, thresholds or filling in missing values made using the test data?
- Do the reported rates follow from the per-case predictions?

## Compare papers

When you audit related papers, compare them with each other too: repeated tables, images or control groups with different labels. First check whether they openly share data. Choose papers by topic or importance, never to target a person or group.

## Report it

- Sort what you have: **confirmed** (anyone can see it in the public files), **unresolved** (say what record would settle it), and **minor** (reporting slips). Only confirmed facts go in the claim.
- Give the exact place, the calculation, matches out of the total, every exception, and which conclusion is affected.
- If one dataset produces several matches, that is one observation, not several.
- Keep separate what the files show, how it might have happened, and what it changes.
- Say what you covered and could not cover. A careful check that finds nothing is a useful result.
- Then follow [the library guide](LIBRARY.md) and [scientific policy](SCIENTIFIC_POLICY.md). Never post personal data from a source file.
