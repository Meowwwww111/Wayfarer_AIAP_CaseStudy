import type { DocumentId, ExampleClaim, IllustrativeDocumentProps } from './types';

export const DOCUMENT_ORDER: DocumentId[] = ['claim', 'flight', 'passengers'];
export const DOCUMENT_NAMES: Record<DocumentId, string> = {
  claim: 'Claim form',
  flight: 'Flight itinerary',
  passengers: 'Passenger count summary',
};

const money = (amount: number) => `S$${amount.toFixed(2)}`;
const sourceClass = (source: string, highlight: string) => highlight === source ? ' source-highlight' : '';
const dayFormat = new Intl.DateTimeFormat('en-SG', {
  day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC',
});

function travelDates(claim: ExampleClaim) {
  const first = new Date(Date.UTC(2026, 10, 16 - claim.days));
  const last = new Date(Date.UTC(2026, 10, 15));
  return { first: dayFormat.format(first), last: dayFormat.format(last) };
}

function PaperBrand({ reference, kind }: { reference: string; kind: string }) {
  return <>
    <header className="paper-brand"><strong>WAYFARER</strong><span>Illustrative example document</span></header>
    <div className="paper-heading"><span>{kind}</span><h1>{reference}</h1></div>
  </>;
}

function PaperFooter({ claim, page, pages }: { claim: ExampleClaim; page: number; pages: number }) {
  return <footer className="paper-footer">
    <span>Fictional design example · {claim.id} · No real traveller data</span>
    <span>Page {page} of {pages}</span>
  </footer>;
}

function ClaimForm({ claim, highlight }: { claim: ExampleClaim; highlight: string }) {
  const dates = travelDates(claim);
  const hasDifference = claim.status === 'difference';
  return <>
    <PaperBrand reference="Tour allowance claim" kind="Finance submission" />
    <div className="paper-meta">
      <div><span>Claim reference</span><strong>{claim.id}</strong></div>
      <div><span>Tour reference</span><strong>{claim.tourCode}</strong></div>
      <div><span>Destination</span><strong>{claim.destination}</strong></div>
      <div><span>Fictional guide ID</span><strong>{claim.guide}</strong></div>
      <div><span>Departure date</span><strong>{dates.first}</strong></div>
      <div><span>Tour end date</span><strong>{dates.last}</strong></div>
      <div data-source="days" className={sourceClass('days', highlight).trim()}>
        <span>Assignment days</span><strong>{claim.days} days</strong>
      </div>
      <div><span>Source revision</span><strong>Revision {claim.revision}</strong></div>
    </div>

    <section className="paper-section">
      <h2>Amounts entered on the claim form</h2>
      <p>These are the amounts submitted by the fictional guide. The officer’s calculated amount and decision are shown separately in the review workspace.</p>
      <div className="paper-line"><div><strong>Daily allowance, as submitted</strong><span>{claim.days} assignment days × {money(claim.rate)}</span></div><strong>{money(claim.days * claim.rate)}</strong></div>
      <div data-source="midnight" className={`paper-line${sourceClass('midnight', highlight)}`}>
        <div><strong>Midnight departure allowance</strong><span>{hasDifference ? 'Additional amount entered by the submitting guide' : 'No midnight addition claimed'}</span></div>
        <strong>{money(hasDifference ? 60 : 0)}</strong>
      </div>
      <div className="paper-line"><div><strong>Large-group addition</strong><span>No addition entered on this illustrative claim</span></div><strong>S$0.00</strong></div>
      <div className="paper-total"><span>Total claimed</span><strong>{money(claim.claimed)}</strong></div>
    </section>

    <section className="paper-section">
      <h2>Submitted explanation</h2>
      <p>{hasDifference
        ? `The guide entered ${money(claim.days * claim.rate)} for the assignment and a further S$60.00 for a departure occurring after midnight. The flight itinerary records scheduled departure at ${claim.scheduled} and actual departure at ${claim.actual} on the following day.`
        : `The guide entered ${money(claim.claimed)} for ${claim.days} assignment days. No separate midnight or large-group addition was included in this example submission.`}</p>
      {hasDifference && <div className="paper-note"><strong>Timing is the review point.</strong><p>The example allowance rule uses scheduled outbound departure. An actual departure after midnight does not by itself establish the midnight addition.</p></div>}
      {claim.status === 'hold' && <div className="paper-note"><strong>Supporting passenger count summary not supplied.</strong><p>The claimed amount can be read from this form, but the calculation remains on hold until the supporting count document is available.</p></div>}
    </section>

    <section className="paper-section">
      <h2>Supporting document checklist</h2>
      <div className="paper-line"><span>Flight itinerary and timing record</span><strong>Supplied</strong></div>
      <div className="paper-line"><span>Passenger count summary</span><strong>{claim.status === 'hold' ? 'Not supplied' : 'Supplied'}</strong></div>
      <div className="paper-line"><span>Currency entered on the form</span><strong>SGD</strong></div>
    </section>

    <section className="paper-signature">
      <div><strong>{claim.guide}</strong><span>Fictional submitting guide · illustrative declaration</span></div>
      <p>Submitted figures are for officer review. This example document does not contain or imply a Finance approval.</p>
    </section>
    <PaperFooter claim={claim} page={1} pages={1} />
  </>;
}

function FlightItinerary({ claim, highlight }: { claim: ExampleClaim; highlight: string }) {
  const dates = travelDates(claim);
  const crossesMidnight = claim.actual < claim.scheduled;
  return <>
    <PaperBrand reference="Flight itinerary" kind="Outbound travel summary · Page 1 of 2" />
    <div className="paper-meta">
      <div><span>Tour reference</span><strong>{claim.tourCode}</strong></div>
      <div><span>Destination</span><strong>{claim.destination}</strong></div>
      <div><span>Departure date</span><strong>{dates.first}</strong></div>
      <div><span>Illustrative booking reference</span><strong>DEMO-{claim.id}-AIR</strong></div>
    </div>
    <section className="paper-section">
      <h2>Outbound journey</h2>
      <div className="paper-line"><span>Origin</span><strong>Singapore</strong></div>
      <div className="paper-line"><span>Destination country / region</span><strong>{claim.destination}</strong></div>
      <div className="paper-line"><span>Service reference</span><strong>Example outbound service</strong></div>
      <div className="paper-line"><span>Timing basis</span><strong>Singapore local time</strong></div>
    </section>
    <section className="paper-section">
      <h2>Departure timing</h2>
      <div data-source="scheduled" className={`paper-line${sourceClass('scheduled', highlight)}`}>
        <div><strong>Scheduled departure</strong><span>{dates.first} · Singapore time</span></div><strong>{claim.scheduled}</strong>
      </div>
      <div className="paper-line"><div><strong>Actual departure</strong><span>{crossesMidnight ? 'Following calendar day · Singapore time' : `${dates.first} · Singapore time`}</span></div><strong>{claim.actual}</strong></div>
      <div className="paper-note"><strong>The two times answer different questions.</strong><p>Scheduled departure is the planned outbound time. Actual departure is the recorded movement time. The illustrative allowance rule refers to the scheduled time.</p></div>
    </section>
    <section className="paper-section">
      <h2>Reading this example</h2>
      <p>This itinerary is a synthetic document created for the Dossier design prototype. It provides a readable timing source next to the submitted claim. It is not an airline booking, a boarding pass, or a real transport record.</p>
      <p>All route descriptions and booking references are fictional. No ticket numbers, traveller names, passport fields, or contact details are included.</p>
    </section>
    <PaperFooter claim={claim} page={1} pages={2} />

    <PaperBrand reference="Timing & assignment notes" kind="Flight itinerary · Page 2 of 2" />
    <div className="paper-meta">
      <div><span>Claim reference</span><strong>{claim.id}</strong></div>
      <div><span>Tour reference</span><strong>{claim.tourCode}</strong></div>
      <div><span>Assignment start</span><strong>{dates.first}</strong></div>
      <div><span>Assignment end</span><strong>{dates.last}</strong></div>
    </div>
    <section className="paper-section">
      <h2>Midnight departure review</h2>
      <table className="paper-table"><thead><tr><th>Item</th><th>Example record</th></tr></thead><tbody>
        <tr><td>Scheduled outbound departure</td><td>{claim.scheduled}</td></tr>
        <tr><td>Actual outbound departure</td><td>{claim.actual}{crossesMidnight ? ' · next day' : ''}</td></tr>
        <tr><td>Scheduled midnight window</td><td>00:00–05:59</td></tr>
        <tr><td>Midnight addition in the calculated example</td><td>S$0.00</td></tr>
      </tbody></table>
      <p>{claim.status === 'difference'
        ? 'The scheduled outbound time is 23:55, before the midnight window. The actual departure at 00:40 does not change that scheduled time. This is why the illustrative calculated amount excludes the extra S$60.00 entered on the claim.'
        : 'The scheduled time falls outside the illustrative midnight window. No midnight addition was entered on this claim form.'}</p>
    </section>
    <section className="paper-section">
      <h2>Assignment cross-check</h2>
      <div data-source="days" className={`paper-line${sourceClass('days', highlight)}`}><span>Assignment duration</span><strong>{claim.days} days</strong></div>
      <div className="paper-line"><span>Daily amount entered on claim</span><strong>{money(claim.rate)}</strong></div>
      <div className="paper-line"><span>Submitted daily allowance subtotal</span><strong>{money(claim.days * claim.rate)}</strong></div>
      <div className="paper-note"><p>The itinerary provides timing context. Passenger count and group-size support are recorded in the separate passenger count summary, when supplied.</p></div>
    </section>
    <section className="paper-section">
      <h2>Document handling note</h2>
      <p>This example contains only the operational details needed for a visual review. It does not reproduce passenger records or a private source PDF. A highlighted line is a navigation aid in the prototype, not a change to the underlying document.</p>
      <p>Officer decisions stay separate from submitted sources. Personal approval must refer to the exact claim revision and calculated amount shown by the review workspace.</p>
    </section>
    <PaperFooter claim={claim} page={2} pages={2} />
  </>;
}

function PassengerSummary({ claim, highlight }: { claim: ExampleClaim; highlight: string }) {
  if (claim.status === 'hold' || claim.guests === null) return <>
    <PaperBrand reference="Passenger count summary" kind="Supporting document status" />
    <div className="paper-meta"><div><span>Claim reference</span><strong>{claim.id}</strong></div><div><span>Tour reference</span><strong>{claim.tourCode}</strong></div></div>
    <section data-source="guests" className={`paper-section${sourceClass('guests', highlight)}`}>
      <h2>Document not supplied</h2>
      <p>The supporting passenger count summary is missing from this fictional submission.</p>
      <div className="paper-note"><strong>No passenger count has been inferred.</strong><p>There is no passenger count preview, hotel count, or group-size verification to display. The calculated amount remains unavailable and approval stays on hold.</p></div>
      <p>Return the claim with a request for the missing document. When supplied, the officer can review the aggregate count alongside the claim and itinerary.</p>
    </section>
    <PaperFooter claim={claim} page={1} pages={1} />
  </>;

  const guests = claim.guests;
  const pairs = Math.floor(guests / 2);
  const singles = guests % 2;
  const dates = travelDates(claim);
  return <>
    <PaperBrand reference="Passenger count summary" kind="Aggregate group record · Page 1 of 3" />
    <div className="paper-meta"><div><span>Tour reference</span><strong>{claim.tourCode}</strong></div><div><span>Destination</span><strong>{claim.destination}</strong></div><div><span>Departure date</span><strong>{dates.first}</strong></div><div><span>Record type</span><strong>Illustrative aggregate counts</strong></div></div>
    <section className="paper-section">
      <h2>Confirmed travelling group</h2>
      <div data-source="guests" className={`paper-line${sourceClass('guests', highlight)}`}><div><strong>Guests, excluding the tour leader</strong><span>Count used for the group-size review</span></div><strong>{guests}</strong></div>
      <div className="paper-line"><span>Tour leader, recorded separately</span><strong>1</strong></div>
      <div className="paper-total"><span>Total travelling party</span><strong>{guests + 1}</strong></div>
      <div className="paper-note"><strong>Aggregate counts only.</strong><p>This example does not include passenger names, birth dates, identity numbers, passport fields, or individual booking records.</p></div>
    </section>
    <section className="paper-section">
      <h2>Outbound count check</h2>
      <table className="paper-table"><thead><tr><th>Count category</th><th>Total</th></tr></thead><tbody><tr><td>Confirmed tour guests</td><td>{guests}</td></tr><tr><td>Additional guests pending confirmation</td><td>0</td></tr><tr><td>Tour leaders</td><td>1</td></tr><tr><td>Total travellers recorded</td><td>{guests + 1}</td></tr></tbody></table>
      <p>The guide is separated from the guest count. Adding the guide to the travelling-party total does not increase the guest count used by the illustrative large-group rule.</p>
    </section>
    <section className="paper-section"><h2>Source scope</h2><p>This synthetic summary is provided only to make the review interaction realistic. Each count is a fictional aggregate. No rows correspond to individual people, and no source archive or real passenger list is connected to the prototype.</p></section>
    <PaperFooter claim={claim} page={1} pages={3} />

    <PaperBrand reference="Hotel group reconciliation" kind="Passenger count summary · Page 2 of 3" />
    <div className="paper-meta"><div><span>Claim reference</span><strong>{claim.id}</strong></div><div><span>Tour dates</span><strong>{dates.first} – {dates.last}</strong></div><div><span>Guest count</span><strong>{guests}</strong></div><div><span>Individual room allocations</span><strong>Not included</strong></div></div>
    <section className="paper-section">
      <h2>Illustrative accommodation totals</h2>
      <table className="paper-table"><thead><tr><th>Accommodation category</th><th>Rooms</th><th>Guests</th></tr></thead><tbody><tr><td>Twin occupancy</td><td>{pairs}</td><td>{pairs * 2}</td></tr><tr><td>Single occupancy</td><td>{singles}</td><td>{singles}</td></tr><tr><td>Guest subtotal</td><td>{pairs + singles}</td><td>{guests}</td></tr><tr><td>Tour leader, separate</td><td>1</td><td>1</td></tr></tbody></table>
      <p>Room categories are included as fictional aggregate totals. They are not room assignments, and the document contains no names or hotel room numbers.</p>
    </section>
    <section className="paper-section">
      <h2>Group-size basis</h2>
      <div className="paper-line"><span>Hotel guests excluding the guide</span><strong>{guests}</strong></div>
      <div className="paper-line"><span>Illustrative large-group threshold</span><strong>31 guests</strong></div>
      <div className="paper-line"><span>Large-group addition in this example</span><strong>S$0.00</strong></div>
      <div className="paper-note"><p>The group count is below the threshold. The guide is recorded separately and is not included in the qualifying guest count.</p></div>
    </section>
    <section className="paper-section"><h2>Reconciliation note</h2><p>The accommodation guest subtotal matches the outbound guest count. The travelling-party total also includes one guide. This distinction is kept visible so the officer can follow the count without opening any individual traveller records.</p></section>
    <PaperFooter claim={claim} page={2} pages={3} />

    <PaperBrand reference="Count verification record" kind="Passenger count summary · Page 3 of 3" />
    <div className="paper-meta"><div><span>Tour reference</span><strong>{claim.tourCode}</strong></div><div><span>Claim revision</span><strong>Revision {claim.revision}</strong></div><div><span>Fictional guide ID</span><strong>{claim.guide}</strong></div><div><span>Summary type</span><strong>Aggregated / illustrative</strong></div></div>
    <section className="paper-section">
      <h2>Aggregate count reconciliation</h2>
      <table className="paper-table"><thead><tr><th>Supporting count</th><th>Guests excluding guide</th></tr></thead><tbody><tr><td>Outbound group summary</td><td>{guests}</td></tr><tr><td>Accommodation guest subtotal</td><td>{guests}</td></tr><tr><td>Final aggregate group count</td><td>{guests}</td></tr><tr><td>Difference between the summaries</td><td>0</td></tr></tbody></table>
      <p>The counts agree in this example. This document supports the group-size review; the separate itinerary supports departure timing and the claim form shows the submitted amount.</p>
    </section>
    <section className="paper-section"><h2>Officer review points</h2><div className="paper-line"><span>Count excludes the tour leader</span><strong>Yes</strong></div><div className="paper-line"><span>Guest count reaches 31</span><strong>No</strong></div><div className="paper-line"><span>Personal approval recorded in this source</span><strong>No</strong></div></section>
    <section className="paper-section"><h2>End of supporting summary</h2><p>All three pages are fictional document views for the design prototype. They contain aggregate figures only. No passenger identity has been provided or inferred.</p><p>A Finance decision belongs to the review workspace and applies to the exact current claim revision and amount. Viewing this summary alone does not approve a claim, create an export, confirm an Accounting import, or release payment.</p></section>
    <PaperFooter claim={claim} page={3} pages={3} />
  </>;
}

export function IllustrativeDocument({ claim, document, highlight }: IllustrativeDocumentProps) {
  if (document === 'flight') return <FlightItinerary claim={claim} highlight={highlight} />;
  if (document === 'passengers') return <PassengerSummary claim={claim} highlight={highlight} />;
  return <ClaimForm claim={claim} highlight={highlight} />;
}
