import type { ClaimView, SourceTarget } from './contracts';
import { human, money } from './api';
import './calculation-breakdown.css';

export default function CalculationBreakdown({ claim, onSource }: { claim: ClaimView; onSource: (target: SourceTarget) => void }) {
  const calculation = claim.calculation;
  const lines = calculation?.line_items ?? [];
  const daily = lines.find(line => line.rule === 'DAILY_ALLOWANCE');
  const midnight = lines.find(line => line.rule === 'MIDNIGHT_DEPARTURE');
  const group = lines.find(line => line.rule === 'LARGE_GROUP');
  // Only a complete server calculation establishes that an absent allowance is zero.
  const complete = Boolean(daily && calculation?.calculated_amount != null);
  const rows = [
    { key: 'daily', title: 'Daily allowance', detail: daily ? `${claim.input.days} days × ${money(calculation?.daily_rate)}` : 'Awaiting validated days and daily rate', amount: daily?.amount, field: 'days' },
    { key: 'midnight', title: 'Post-midnight departure', detail: `Scheduled ${claim.input.scheduled_departure || 'unknown'} · qualifying window 00:00–05:59`, amount: midnight?.amount ?? (complete ? '0.00' : undefined), field: 'scheduled_departure' },
    { key: 'group', title: 'Large group', detail: `${claim.input.rooming_guests ?? 'Unknown'} hotel guests · qualifies from 31 guests, excluding the tour leader`, amount: group?.amount ?? (complete ? '0.00' : undefined), field: 'rooming_guests' },
  ];
  return <section className="claim-calculation" aria-label="Calculation breakdown">
    <h3>Calculation breakdown</h3>
    {daily && <p className="calculation-equation">{claim.input.days} days × {money(calculation?.daily_rate)} = {money(daily.amount)}</p>}
    {rows.map(row => <div className="breakdown-row" key={row.key}><div><button className="evidence-link" onClick={() => onSource({ field: row.field })}>{row.title}</button><small>{row.detail}</small></div><strong>{money(row.amount)}</strong></div>)}
    {lines.filter(line => !['DAILY_ALLOWANCE', 'MIDNIGHT_DEPARTURE', 'LARGE_GROUP'].includes(line.rule)).map((line, index) => <div className="breakdown-row" key={`${line.rule}-${index}`}><div><span>{line.rule === 'OPS_TOTAL_OVERRIDE' ? 'Ops total adjustment' : human(line.rule)}</span><small>{line.description}</small></div><strong>{money(line.amount)}</strong></div>)}
    <div className="breakdown-total"><span>Calculated total</span><strong>{money(calculation?.calculated_amount)}</strong></div>
    {!complete && <p className="muted">{calculation?.status === 'Superseded' ? 'This claim has been replaced by a later claim.' : 'A complete breakdown is unavailable until the required evidence is validated.'}</p>}
  </section>;
}
