// Presentation helpers for GET /api/invoices/anomalies/ (pure, unit-tested).

// The backend flags at score >= 1 (each method divided by its own threshold,
// then averaged). Scores just over 1 are borderline by construction; a score
// of 2+ means the invoice is at least twice as far out as the thresholds.
export function severity(score) {
  if (score >= 2) return { label: 'Strong', color: 'error' };
  return { label: 'Borderline', color: 'warning' };
}

const fmt = (n) => Number(n).toLocaleString('en-US', { maximumFractionDigits: 2 });

// One sentence a non-statistician can read.
export function explain(a) {
  const amount = Number(a.amount);
  const median = Number(a.group_median);
  let ratio = '';
  if (median > 0) {
    const r = amount / median;
    ratio = r >= 1
      ? `${fmt(r.toFixed(1))}× the typical ${a.invoice_type} (${fmt(median)})`
      : `${fmt((1 / r).toFixed(1))}× smaller than the typical ${a.invoice_type} (${fmt(median)})`;
  }
  const methods = [];
  if (a.flagged_by.includes('robust_z')) methods.push(`robust z = ${fmt(a.robust_z.toFixed(1))}`);
  if (a.flagged_by.includes('iqr')) methods.push(`${fmt(a.iqr_distance.toFixed(1))} IQRs outside the middle 50%`);
  const why = methods.length ? `; ${methods.join(', ')}` : '';
  return `${ratio}${why}`;
}

// Groups that were too small to score, for an honest "not checked" note.
export function insufficientGroups(groups) {
  return groups.filter((g) => g.status === 'insufficient_data');
}
