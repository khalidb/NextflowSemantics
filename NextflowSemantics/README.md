# NextflowSemantics

A lightweight prototype for the paper **"A Formal Core Semantics for Nextflow Workflows"**.

The project symbolically executes a **restricted Nextflow-style core fragment** and computes:

- the **semantic provenance graph** induced by the formal semantics,
- the **observed provenance graph** obtained by hiding non-observable components,
- the **missing dependencies** that exist semantically but are not externally observable,
- and simple **quantitative metrics** of provenance incompleteness.

The prototype is intentionally aligned with the formal model in the paper rather than with the full Nextflow runtime. It is designed for **representative workflow fragments** derived from RNA-seq, ChIP-seq, and Sarek.

## Repository layout

```text
NextflowSemantics/
├── README.md
├── nextflow_semantics.py      # simulator and provenance builder
├── run_all.py                 # runs all bundled workflow fragments
├── workflows/                 # JSON workflow fragments
│   ├── rnaseq_fragment.json
│   ├── chipseq_fragment.json
│   └── sarek_fragment.json
└── results/                   # generated outputs
    ├── summary_metrics.json
    ├── rnaseq_fragment/
    ├── chipseq_fragment/
    └── sarek_fragment/
```

## Supported workflow fragment

The current prototype supports three component types:

- `map`
- `process`
- `branch`

Each component can be marked as:

- **observable**: contributes to observed provenance,
- **non-observable**: contributes only to semantic provenance.

This mirrors the distinction in the paper between:

- **user-defined processes** that can usually be externally observed, and
- **internal operators** such as `map` and `branch` whose provenance effects may be hidden.

## Input format

Workflow fragments are described in JSON. A specification contains:

- `name`: workflow/fragment name
- `inputs`: initial channel contents (symbolic data values)
- `components`: ordered workflow components

### Example component definitions

#### Map

```json
{
  "name": "trim_reads",
  "type": "map",
  "observable": false,
  "inputs": ["reads"],
  "outputs": ["trimmed_reads"],
  "output_templates": ["{0}|trimmed"]
}
```

#### Process

```json
{
  "name": "align_hq",
  "type": "process",
  "observable": true,
  "inputs": ["normalized_hq", "ref_align"],
  "outputs": ["bam_hq"],
  "output_templates": ["ALIGN({0},{1})"]
}
```

#### Branch

```json
{
  "name": "route_by_quality",
  "type": "branch",
  "observable": false,
  "input": "trimmed_reads",
  "routes": [
    {"output": "hq_reads", "condition": {"kind": "contains", "text": "PASS"}}
  ],
  "default_output": "lq_reads"
}
```

Supported branch conditions:

- `contains`
- `contains_any`
- `starts_with`
- `ends_with`
- `equals`

## Running the prototype

### Run one workflow fragment

```bash
python nextflow_semantics.py --spec workflows/rnaseq_fragment.json --outdir results/rnaseq_fragment
```

### Run all bundled fragments

```bash
python run_all.py
```

## Outputs

For each workflow fragment, the prototype writes:

- `trace.json` — symbolic execution trace
- `metrics.json` — provenance completeness metrics
- `semantic_provenance.dot` — semantic provenance graph (Graphviz DOT)
- `observed_provenance.dot` — observed provenance graph (Graphviz DOT)
- `missing_dependencies.dot` — dependencies present semantically but not observed
- `channels_final.json` — final channel contents after symbolic execution

A global summary is written to:

- `results/summary_metrics.json`

## Metrics

The main metric reported by the prototype is the **missing-dependency ratio**:

\[
\frac{|E^{sem} \setminus E^{obs}|}{|E^{sem}|}
\]

where:

- \(E^{sem}\) is the set of semantic provenance edges,
- \(E^{obs}\) is the set of observed provenance edges.

The prototype also reports:

- total semantic dependencies,
- total observed dependencies,
- total missing dependencies,
- breakdown of missing dependencies by component,
- breakdown of missing dependencies by component type.

## Bundled workflow fragments

The repository contains three representative fragments inspired by workflows discussed in the paper:

- **RNA-seq**
- **ChIP-seq**
- **Sarek**

These are **not full implementations** of the original workflows. They are representative subfragments restricted to the constructs covered by the formal semantics.

## Included results

The repository already contains generated outputs for the bundled fragments.

### Summary metrics

| Fragment | Semantic edges | Observed edges | Missing edges | Missing ratio |
|---|---:|---:|---:|---:|
| ChIP-seq | 43 | 21 | 22 | 0.512 |
| RNA-seq | 50 | 26 | 24 | 0.480 |
| Sarek | 78 | 38 | 40 | 0.513 |

These results illustrate that observed provenance is a **sound but incomplete** approximation of semantic provenance, and that hidden operators can account for a substantial fraction of missing dependencies.

## Requirements

The prototype uses only the Python standard library.

- Python 3.9+

Optional:

- Graphviz, if you want to render `.dot` files to images.

Example:

```bash
dot -Tpng results/rnaseq_fragment/semantic_provenance.dot -o results/rnaseq_fragment/semantic_provenance.png
```

## Notes

- The simulator uses a **deterministic symbolic execution strategy** over a restricted fragment.
- The goal is not to reproduce the full Nextflow runtime, but to operationalize the formal semantics in the paper.
- The symbolic data identifiers (`d1`, `d2`, ...) are artificial and exist only to make data dependencies explicit.

## Citation / usage in the paper

A suitable description in the paper is:

> We implemented a lightweight prototype for the core workflow fragment formalized in this paper. Given a workflow instance, the prototype symbolically executes the semantics, constructs the corresponding semantic provenance graph, computes the observed provenance graph obtained by hiding internal operators, and quantifies the resulting gap through a missing-dependency ratio.

