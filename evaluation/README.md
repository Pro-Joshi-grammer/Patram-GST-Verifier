# GST-221 • locked arithmetic evaluation
This is a repeat evaluation on a previously inspected synthetic benchmark. All 197 public test originals and 24 modified copies are scored separately. The 24 edits are paired with originals already in the 197. The run includes 35 original and 4 edited thermal pages. It measures printed arithmetic under the implemented schema. It cannot establish intent, authenticity or legal tax compliance.

Use a CPU Colab runtime. Cell 1 verifies inputs and runs local OCR. Cell 2 starts one billable Modal A100 worker at a time, checkpoints each batch and downloads the sealed results. The notebook packages the same source used here. From a clean directory with Python 3.13, English Tesseract and the dependencies in requirements.txt, use:

    python evaluate.py --run

Authenticate with Modal first. The Modal workspace secret patram-hf needs HF_TOKEN with access to the pinned model. No demo key is used. The GPU receives the inference files and image bytes. No labels, page identifiers, manual rectangles or earlier predictions are used to generate decisions. The model uses trust_remote_code at the locked revision.

For local scoring from a completed result, extract its contents in a new folder. Keep the original zip and pass its path. This uses no GPU and needs only Python and Pillow.

    python evaluate.py --replay /path/to/GST221_Final_Results.zip

The lock hashes identify inputs and code, and detect accidental changes. They do not attest who ran the experiment. Failed or interrupted attempts may have additional billable time. Run the live cell again only after the previous app stops. A complete archive is replayed automatically. Partial runs resume only inside the same runtime. Do not combine checkpoints across changes to the environment, source or policy.

## Decision stages
One unscored warm-up per worker. Each case gets a layout read, then full and broad-crop numeric reads when the header is recognized. Same raw reads support all stages.

* single uses only the header and full-page read with per-equation arithmetic. Receipts, invalid reads and unresolved rounding are held.
* initial uses the previous dual-read and layout safeguards, including single-item, omitted-row, uncertain sign and rounding checks.
* prior adds one invoice-wide consistent rounding mode or the limited IGST-receipt check, only on review.
* final permits targeted resolution only for outstanding supported numeric disagreements. The Tesseract locator uses a 1.33× pass and a 2× fallback with independent header agreement. Its 1.33× and sharpened 5× and 6× number crops may support one original Patram choice when two valid values agree with no other valid crop vote. Otherwise the adaptive Patram close-up and its Tesseract counterpart must agree on an original choice. Conflicting parseable adaptive reads or locator tokens veto either route. Close-ups use the existing page geometry and OCR boxes. All remaining disagreements and arithmetic checks must pass before a new MATCH. A targeted correction cannot change an existing flag or manufacture a new MISMATCH. Round-off signs are never repaired, no null becomes an active tax zero, and malformed decimal strings receive no vote.

Report original clears, false flags, altered detections, silent passes, separate reviews and correct pairs. A review counts as neither correct automation nor a detection. This benchmark does not measure field-level accuracy. The deliberately edited challenge swaps 12 pairs of prices and 12 pairs of taxable line values. The challenge does not cover all invoice errors.

## Data and timing
Divya52, Indian GST invoices, CC BY 4.0, https://huggingface.co/datasets/Divya52/indian-gst-invoices at fece40b9a96ac3949934fc05c714853a5283d730. https://creativecommons.org/licenses/by/4.0/ . Changes include normalized references, renamed files, local image crops and the 24 region swaps in edits.json. Public files use byte hashes. Rebuilt edits use RGB pixel and dimension hashes to allow lossless PNG encoding changes. Model bharatgenai/Patram1.5-7B at 02bef1fe7f87ee19288aacca852a7314567e3d96. Model weights are not included.

summary.txt and metrics.json give invoice counts. decisions.csv records each case and proposed changes. errors.csv lists false flags and silent passes. records.json contains both original observations and crop evidence. timing.json provides median, p95, cumulative CPU and GPU estimates. prep.json stores client environment and preparation time. attempts.json stores client run times, including the active Modal context. Worker, inference and local intervals overlap. Cost estimates use the earlier assumed GPU rate, not actual charges. Runtime, OCR libraries and numerical kernels can change fresh outputs. Report every run honestly.
