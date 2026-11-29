# Organic marketing

Run `bodive campaign-preview DOSSIER es YYYY-MM-DD` (or `en`) to generate three private draft posts across seven days for the supported budget spreadsheet. Dates are proposed only; no scheduler or external account is invoked. Metrics remain unknown, cost is zero, and separate human review and authorization are required before any external use. No claims of actual sales or demand. Other topics are refused until reviewed templates exist.

## Client profitability pilot

Generate a private workbook with `bodive catalog-preview client_profitability REVIEW.xlsx`.
The example row covers the difference between work value, invoicing and collections.
Test the spreadsheet in an application that recalculates formulas before handoff.

Use distinct links for owned traffic, approved community posts and opt-in messages after
authorization. Keep placements, dates and links in a private campaign log. Each link
should have a stable source identifier supported by the checkout provider.

Use `bodive pilot-metrics metrics.json` with aggregated counts for a single dated cohort.
Supply a channel only when its counts can be established from attribution and verified
order records. Use null for checkout starts when the provider doesn't report it. Keep the purchaser details and payment records outside the metrics input.

```json
[
  {"channel": "owned", "visits": 20, "checkout_starts": 4, "paid_orders": 3, "refunded_orders": 1}
]
```

The numbers above are synthetic. The report computes retained orders and retained
conversion per channel. It doesn't write revenue to the ledger. Revenue still follows
the existing reconciliation and approval process.
