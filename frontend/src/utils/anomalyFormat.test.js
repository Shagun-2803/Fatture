import { severity, explain, insufficientGroups } from './anomalyFormat';

const base = {
  amount: 7800, group_median: 600, invoice_type: 'expense',
  robust_z: 104.65, iqr_distance: 78.56, flagged_by: ['robust_z', 'iqr'],
};

test('severity: 2 and above is strong, below is borderline', () => {
  expect(severity(41.1).label).toBe('Strong');
  expect(severity(2).label).toBe('Strong');
  expect(severity(1.06).label).toBe('Borderline');
});

test('explain gives the ratio to the typical amount and the reasons', () => {
  expect(explain(base)).toBe(
    '13× the typical expense (600); robust z = 104.7, 78.6 IQRs outside the middle 50%'
  );
});

test('explain describes low outliers as smaller', () => {
  const low = { ...base, amount: 30, robust_z: -8, flagged_by: ['robust_z'] };
  expect(explain(low)).toBe('20× smaller than the typical expense (600); robust z = -8');
});

test('insufficientGroups keeps only groups that could not be scored', () => {
  const groups = [{ status: 'ok' }, { status: 'insufficient_data', n: 3 }];
  expect(insufficientGroups(groups)).toEqual([{ status: 'insufficient_data', n: 3 }]);
});
