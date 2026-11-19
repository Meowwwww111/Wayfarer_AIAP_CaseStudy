export type ClaimStatus = 'ready' | 'difference' | 'hold';
export type DocumentId = 'claim' | 'flight' | 'passengers';

export interface ExampleClaim {
  id: string;
  destination: string;
  tourCode: string;
  guide: string;
  days: number;
  rate: number;
  claimed: number;
  calculated: number | null;
  scheduled: string;
  actual: string;
  guests: number | null;
  receivedAt: string;
  revision: number;
  status: ClaimStatus;
}

export interface ExampleDecision {
  outcome: 'approved' | 'returned';
  amount: number | null;
  reason: string;
  revision: number;
}

export interface IllustrativeDocumentProps {
  claim: ExampleClaim;
  document: DocumentId;
  highlight: string;
}

export type WorkspaceRole = 'finance' | 'engineer';
export type FlagCategory = 'missed_issue' | 'incorrect_warning' | 'wrong_fact' | 'other';
export type FlagStatus = 'open' | 'in_review' | 'confirmed' | 'dismissed';

export interface AIFlag {
  id: string;
  claimId: string;
  claimRevision: number;
  originalStatus: ClaimStatus;
  category: FlagCategory;
  note: string;
  document: DocumentId;
  sourceSummary: string;
  claimed: number;
  calculated: number | null;
  createdAt: string;
  status: FlagStatus;
  resolution: string;
  queuedForEvaluation: boolean;
}

export type FlagUpdate = Partial<Pick<AIFlag, 'status' | 'resolution' | 'queuedForEvaluation'>>;

export interface EngineeringEvent {
  id: string;
  at: string;
  title: string;
  detail: string;
  unread: boolean;
}

export interface EngineeringWorkspaceProps {
  claims: ExampleClaim[];
  flags: AIFlag[];
  onUpdateFlag: (id: string, update: FlagUpdate) => void;
  events: EngineeringEvent[];
  onMarkEventsRead: () => void;
  homeVersion: number;
}

export interface FlagsPanelProps {
  flags: AIFlag[];
  onUpdateFlag: (id: string, update: FlagUpdate) => void;
}
