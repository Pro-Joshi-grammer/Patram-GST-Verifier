# Patram GST Invoice Verifier
Sankarsh Joshi, Patram InnoVision Track 3

 
[Open the interactive demo](https://lucent-dodol-c871f9.netlify.app/)

Patram 1.5 reads the invoice. The verifier checks each line, GST, signed rounding and the total. It highlights discrepancies and routes uncertain readings to a person.

| GST-221 repeat evaluation | Originals cleared | False flags | Alterations detected | Altered copies cleared | Reviews |
|---|---:|---:|---:|---:|---:|
| Single read + arithmetic |113/197|33|23/24|0|52|
| Final verifier |120/197|0|21/24|0|80|

These synthetic pages were used during development. Median model time was 9.79 seconds. The hosted demo uses saved reads. The optional live server has not been tested end to end with a GPU.
## Interactive demo (no account needed)
Open site/index.html or host the contents of site/ on a static HTTPS site. Select a PDF, download it, and use Open PDF. Exact file matching by SHA-256 selects saved Patram 1.5 7B BF16 results. Unrecognized files get no verdict. Model readings shows the saved model text. The offline page does not run inference. PDFs contain the benchmark page images, packaged after evaluation.
Examples 01, 03 and 05 have swapped amounts or prices. 02 and 04 are their unaltered counterparts for 01 and 05 respectively. Compare 01 and 02, which both show a taxable subtotal of ₹45,340.

## Reproduce all 221 decisions, no GPU
Use Python 3.13 in a fresh virtual environment. Run from the extracted folder.
    
    python -m pip install Pillow
    cd evaluation
    python evaluate.py --replay ../GST221_Final_Results.zip

For new inference on all 221 pages, follow evaluation/README.md. This costs GPU credits.

## New invoice upload (optional, billable, local UI with Modal GPU)
Use Linux, Python 3.13 and English Tesseract on PATH. From the project root:

    python -m pip install -r evaluation/requirements.txt PyMuPDF
    python -m modal setup

In your Modal workspace create secret patram-hf containing HF_TOKEN with access to bharatgenai/Patram1.5-7B. Never put keys into the site. Run:

    python serve.py

Open http://127.0.0.1:8765/ and choose Run PDF on Modal. Use a single unencrypted, permitted synthetic or redacted invoice page under 5 MB. Rendering and CPU OCR run locally. The image and any targeted crops go to a Modal A100 using the frozen reader. A cold start may take several minutes. Keep the terminal open. Stop with Ctrl+C. Do not expose this local server publicly. The live route is separate from sample replay. PDF rendering may change pixels and predictions.

## Scope
The GST-221 repeat evaluation used 197 synthetic originals and 24 altered copies previously seen during development. 120 originals cleared, 21 alterations flagged, 80 reviews. No false flags or silent passes observed. Arithmetic consistency cannot establish fraud. No generalization claim.
Data from Divya52, Indian GST Invoices, https://huggingface.co/datasets/Divya52/indian-gst-invoices under https://creativecommons.org/licenses/by/4.0/ . Adaptations include region swaps, PDF wrappers, crops and overlays. See evaluation/README.md for versions and limitations. Model weights are downloaded by the live worker, not bundled.
