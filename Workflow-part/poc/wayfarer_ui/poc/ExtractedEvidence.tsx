import { useState } from 'react';
import type { ClaimInput } from '../src/types';
import type { SourceDocument, SourceTarget } from './contracts';
import { money } from './api';

const fields: [keyof ClaimInput, string][] = [
  ['claimed_amount', 'Claimed amount'], ['tour_code', 'Tour'], ['tour_leader_id', 'Guide'],
  ['days', 'Tour days'], ['scheduled_departure', 'Scheduled departure'],
  ['rooming_guests', 'Hotel guests'], ['region', 'Region'], ['hr_status', 'HR status'],
  ['ops_status', 'Operations status'], ['ops_daily_rate', 'Operations daily rate'], ['ops_total', 'Operations total'],
];
export default function ExtractedEvidence({ input, documents, onSource }: {
  input: ClaimInput; documents: SourceDocument[]; onSource: (target: SourceTarget) => void;
}) {
  const [active, setActive] = useState('');
  return <section className="extracted-evidence" aria-label="Extracted field comparison" tabIndex={0}>
    <header><h2>Source evidence & extracted fields</h2><p>Field review decisions are not recorded. A citation link is not a match confirmation.</p></header>
    <div className="evidence-columns" aria-hidden="true"><span>Source evidence</span><span>Extracted value</span></div>
    {fields.filter(([field]) => {
      const hasCitation = input.citations?.some(citation => citation.field === field);
      if (['ops_status', 'ops_daily_rate', 'ops_total'].includes(field)) {
        const value = input[field];
        return hasCitation || (value !== null && value !== undefined && value !== '');
      }
      return field in input || hasCitation;
    }).map(([field, label]) => {
      const value = input[field]; const missing = value === null || value === undefined || value === '';
      const citations = input.citations?.filter(citation => citation.field === field) || [];
      const formatted = missing ? 'Unavailable' : ['claimed_amount', 'ops_daily_rate', 'ops_total'].includes(field) ? money(value) : String(value);
      return <article className="evidence-field" key={field} data-active={active === field}>
        <div className="evidence-source"><h3>{label}</h3>{citations.length ? citations.map((citation, index) => {
          const doc = documents.find(item => item.name === citation.document);
          return <div className="evidence-citation" key={index}><blockquote>{citation.quote}</blockquote>{doc && ['Available', 'Replaced'].includes(doc.state) ? <button className="evidence-location" onClick={() => { setActive(field); onSource({ documentId: doc.document_id, field, ...(citation.page !== null ? { page: citation.page } : {}) }); }}>{doc.kind}{citation.page !== null ? ` · Page ${citation.page}` : ' · Source reference'}</button> : <span className="muted">{citation.document.split('/').at(-1)}{citation.page !== null ? ` · Page ${citation.page}` : ''} · Source unavailable</span>}</div>;
        }) : <p className="muted">No source citation recorded</p>}</div>
        <div className="evidence-value"><span className="sr-only">Extracted value: </span><strong className={missing ? 'muted' : ''}>{formatted}</strong>{missing && <span className="evidence-missing">Missing value</span>}<small>Review status: Not recorded</small></div>
      </article>;
    })}
  </section>;
}
