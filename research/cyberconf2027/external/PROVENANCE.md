# External datasets (not vendored)

Third-party data used for external validation. The data files are not committed
(see `.gitignore` here). Fetch them again from the pinned revision and compare
the SHA-256 before use. Both sets are synthetic by their authors' statement; no
real personal data is expected, and none is added by this study.

Downloaded 2026-11-25 (Asia/Bangkok) with
`https://huggingface.co/datasets/<id>/resolve/<revision>/<file>`.

## DuckerMaster/Thai-PII-Synthetic

- Licence: CC-BY-4.0 (dataset card and `LICENSE`).
- Revision: `dcf1b695e4be330c97c200e0a86a7bd8696da4f1` (last modified 2026-10-29).
- Local folder: `duckermaster-thai-pii-synthetic/`.
- Used file: `data/test.json`, 1,964,600 bytes, SHA-256 prefix `51B04306A9810035`.
- Shape seen: 2,000 records, 1,031 distinct `template_id`; fields `id`, `text`,
  `entities` (`start`, `end`, `label`, `value`), `split`, `template_id`.
- Entity counts in the test file: NAME 1,841; ADDRESS 1,390; PHONE 1,128;
  BANK_ACC 492; ID_CARD 420; BANK 410; EMAIL 371.
- Also fetched: `README.md`, `LICENSE`, `ANNOTATION_GUIDELINE.md`, `SAFETY.md`,
  `data/manifest.json`, `config/id2label.json`, `config/generator_config.yaml`.

## Datchthana/thai-pdpa-pii-synthetic

- Licence: Apache-2.0 (dataset card).
- Revision: `c28d0cc87645d5de0636507a7cf84e768c7997d5` (last modified 2026-10-19).
- Local folder: `datchthana-thai-pdpa-pii-synthetic/`.
- Used file: `test.jsonl`, 4,240,540 bytes, SHA-256
  `79175ce8cd8a0e32b25b72a68c4e937c4f6155b81d966b16943a7dc221ec7dbb`
  (matches the dataset's own `FROZEN.sha256`).
- Shape seen: 735 records; fields `id`, `state`, `questions`, `meta`
  (`meta.pii_spans` holds `type` and `value`, with no character offsets).
- Also fetched: `README.md`, `QA_REPORT.md`, `FROZEN.sha256`, `samples.md`.
- Status: not yet decided whether this set is usable; it has no span offsets.

## Not checked yet

- Whether ID_CARD values in the DuckerMaster set pass the Thai ID checksum.
- Whether either set overlaps the value generators in this repository.
