import type { ClaimStatus, ExampleClaim } from './types';

// Throwaway Dossier examples. Generated locally; no records come from the real app.
export function createExampleClaims(): ExampleClaim[] {
  const destinations = [
    { name: 'Japan', code: 'JP', rate: 80 },
    { name: 'Korea', code: 'KR', rate: 70 },
    { name: 'Europe', code: 'EU', rate: 95 },
    { name: 'Taiwan', code: 'TW', rate: 70 },
    { name: 'Vietnam', code: 'VN', rate: 70 },
    { name: 'Australia', code: 'AU', rate: 95 },
  ];
  const start = Date.parse('2026-11-17T08:00:00+08:00');

  return Array.from({ length: 400 }, (_, index): ExampleClaim => {
    const destination = destinations[index % destinations.length];
    const status: ClaimStatus = index % 11 === 7 ? 'hold' : index % 4 === 0 ? 'difference' : 'ready';
    const days = 4 + index % 6;
    const base = days * destination.rate;
    const localReceived = new Date(start + index * 4 * 60_000 + 8 * 60 * 60_000);
    const claim: ExampleClaim = {
      id: `C-${1042 + index}`,
      destination: destination.name,
      tourCode: `${destination.code}-2611-${String(index + 1).padStart(3, '0')}`,
      guide: `DEMO-G${String(index % 64 + 1).padStart(3, '0')}`,
      days,
      rate: destination.rate,
      claimed: base + (status === 'difference' ? 60 : 0),
      calculated: status === 'hold' ? null : base,
      scheduled: status === 'difference' ? '23:55' : '09:20',
      actual: status === 'difference' ? '00:40' : '09:35',
      guests: status === 'hold' ? null : 18 + index % 13,
      receivedAt: localReceived.toISOString().replace('.000Z', '+08:00'),
      revision: 1 + index % 3,
      status,
    };
    if (index === 0) return {
      ...claim, destination: 'Japan', days: 6, rate: 80, claimed: 540,
      calculated: 480, status: 'difference', scheduled: '23:55', actual: '00:40', guests: 24, revision: 3,
    };
    if (index === 1) return {
      ...claim, destination: 'Korea', days: 5, rate: 70, claimed: 350,
      calculated: 350, status: 'ready', guests: 22, revision: 1,
    };
    if (index === 2) return {
      ...claim, destination: 'Europe', days: 8, rate: 95, claimed: 760,
      calculated: null, status: 'hold', guests: null, scheduled: '21:15', actual: '21:30', revision: 2,
    };
    return claim;
  });
}
