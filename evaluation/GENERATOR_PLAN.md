# Synthetic dataset generator plan

The manifest reserves 20 cases. Its IDs are local and require mapping to any cases in the Bridge console. For example, an `invoice-001` was previously imported and its relationship to the local case needs verification.

1. Define fictional suppliers, line items, and printed values in versioned source records. Use fixed seeds for layouts and image transformations. Assign distinct source invoices and layout variants across the practice and held-out splits.
2. Render text PDFs, rasterize simulated scans into PDFs, and transform simulated photographs into JPEGs. Record the renderer version, seed, and document checksum for each case.
3. Prepare expected answers from the rendered invoices. Have a separate reviewer check every answer against the visible document, including line order, nulls, ambiguous fields, and printed totals that differ from calculated totals. Record expected backend review outcomes separately.
4. Confirm supported Bridge file formats, category values, and matching for nested arrays and nullable fields. Generate the console import and API case upload files only after verifying their respective formats.
5. Tune on practice cases. Reserve held-out cases for the final comparison. Record actual sample size, accuracy, review outcomes, latency, and billed cost after an approved run.

Thirteen practice cases are reproducible from the public checkout. The seven held-out cases have been generated and locally verified. Their source inputs, documents, answers, and per-case results are retained in private review material. A local checkout with `held_out/source.json` can regenerate both splits.
