# AI Sign-Off

Two working papers examine what an approval tells us about a repair and how to test a forecast of the review process. They share a study design, a supplement and one replication release.

| Working paper | Question | Result |
| --- | --- | --- |
| [What Does an AI Sign-Off Certify?](replication/paper/manuscript.pdf) | What did hidden tests find at the end of runs with an approval? | Of 150 such runs, 23 ended with a planted defect. No record establishes both the scope of the approval and a match between the reviewed and tested versions. The approved-version defect rate is unknown. |
| [Testing Forecast Gains in Clustered AI Review Loops](replication/paper/methods.pdf) | Can the proposed test control false declarations when outcomes within a work depend on each other? | A constructed null gives a 2.5698% false declaration rate at a 1.25% budget. A conditional test passed 13 of 32 simulated panels. Under the full model the upper bound was 21.23 expected passes, short of the target of 26. |
| [Study Design and Audit](replication/paper/supplement.pdf) | How were the pilot, outcome definitions and checks set up? | The proposed confirmatory experiment stopped before collection. For the nine-work example in the design check, see Section 2 of the methods paper. |

The empirical analysis is retrospective. It uses planted labels and relates decisions to final workspaces by run. Among multiple-defect approvals on changes with a standalone miss, the missed defect remained in 15 of 24 opportunities and other defects in one of 33. The comparison was chosen after inspection. It cannot establish a reviewer effect. The methods results use fixed synthetic panels and leave performance on live reviews open.

## Reproduce the results

From a clean checkout or the [extracted v1.0.0 source](https://github.com/Feldsparc/ai-signoff/archive/refs/tags/v1.0.0.zip), run this command with Python 3.9 or later.

~~~sh
python3 -IBS reproduce.py
~~~

The runner checks the [manifest](manifest.json), copies the inputs into a temporary directory and runs the [analysis](replication/run.py) and [independent assertions](checks.py). It uses the standard library. No credentials, model calls or network connection are needed. For checksums alone, append `--check`.

* **Empirical paper.** The [tables](replication/tables/) join the last completed verdict to the final tests. The [benchmark extracts](replication/benchmark/) provide a separate count check. The [analysis](replication/analysis/) matches changes and defect identifiers, checks timing, refits the predictive contrasts with whole changes held out, and compares the scores to the stored results. Rows for self-review are a separate control. The limits for ten excluded cells assume hypothetically that every one ended in approval.
* **Methods paper.** The [nine-work example](replication/examples/seed3.csv) permits the first reviews to change. The [repair-only inputs](replication/analysis/works.csv) fix them. The replay verifies the counterexamples, reconstructed retention probabilities, conditional test decisions, timing decomposition and randomised limits. It starts from saved scores and simulated outcomes. It does not rerun the original simulation or train new panels.
* **Supplement.** The replay checks the development splits and Equation 12. The [paired snapshot example](replication/tables/snapshot.py) uses synthetic fixtures only. The pilot counts are provisional. Individual pilot records and grades are excluded, so this release cannot regrade those observations.

## Optional source checks

The [Cross-Review Bench v1.0.0 release](https://github.com/lploc94/cross-review-bench/releases/tag/v1.0.0) and the [score snapshot](https://github.com/lploc94/cross-review-bench/blob/4f3def6b1cf4d1f209cdda8dcc47f6c300e81d4c/results/scores.jsonl) supply the benchmark records. The projection scripts verify the pinned inputs they read. With `zstd` installed and `scores` and `runs` set to the local paths of `scores.jsonl` and `runs-final-public.tar.zst`, the following checks rebuild four ledgers and print diagnostic counts.

~~~sh
set -eu
out=$(mktemp -d)
python3 -B replication/tables/records.py "$scores" "$runs" "$out/verdicts.csv"
python3 -B replication/tables/linkage.py "$runs" "$out/linkage.csv"
python3 -B replication/tables/patches.py "$runs"
python3 -B replication/analysis/extract.py "$scores" "$runs" "$out"
for f in verdicts.csv linkage.csv
do
  cmp "$out/$f" "replication/tables/$f"
done
for f in looks.csv repairs.csv
do
  cmp "$out/$f" "replication/analysis/$f"
done
~~~

For the [TeX sources](replication/paper/), the reference build used Tectonic 0.17.0 with its cached bundle. In a writable copy of that directory run the following commands. Typesetting and source checks are separate from the offline replay.

~~~sh
export SOURCE_DATE_EPOCH=1798358400 TZ=UTC
tectonic -C manuscript.tex
tectonic -C methods.tex
tectonic -C supplement.tex
~~~

## Credit and reuse

Cite the paper you use by title and identify [the distribution](CITATION.cff) by version. [Terms, data attribution and disclosure](NOTICE.md) describe the overlap with earlier benchmark analysis and the roles of automated tools and independent reviews. These [working drafts](RELEASE.md) carry no claim of peer-reviewed acceptance.
