import { lazy, Suspense, useEffect, useRef, useState } from "react";
import {
  ArrowDownLeft,
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  ChevronRight,
  FileText,
  Flag,
  FlaskConical,
  History,
  Layers3,
  Play,
  RefreshCw,
  Rocket,
  SlidersHorizontal,
} from "lucide-react";
import {
  aborted,
  api,
  date,
  human,
  money,
  object,
  safeError,
  textValue,
  type AppUser,
  type JsonObject,
} from "./api";
import {
  authFailure,
  useResource,
  type Command,
  type PreferencesController,
} from "./hooks";
const OriginalDocument = lazy(() => import("./OriginalDocument"));
import "./maintenance.css";

type Stage = "flags" | "improve" | "evaluate" | "releases";
interface Metrics {
  amount_accuracy: number | null;
  correct_amounts: number;
  total_cases: number;
  field_precision: number | null;
  field_recall: number | null;
}
interface DemoFlag {
  flag_id: string;
  claim_id: string;
  title: string;
  note: string;
  root_cause: string;
  state: string;
  seeded: boolean;
  resolution_note?: string;
}
interface Candidate {
  candidate_id: string;
  label: string;
  change_note: string;
  prompt_addendum: string;
  configuration_digest: string;
  replay_compatible?: boolean;
  created_at: string;
}
interface Evaluation {
  job_id: string;
  candidate_id: string;
  mode: "replay" | "live";
  state: string;
  passed: boolean;
  result: {
    metrics?: Metrics;
    usage?: JsonObject | null;
    elapsed_ms?: number | null;
    cases?: JsonObject[];
    measurement_label?: string;
    error?: string;
  } | null;
  created_at: string;
  completed_at?: string;
}
interface Overview {
  dataset: {
    dataset_id: string;
    case_count: number;
    source_digest: string;
    labels_digest: string;
    field_label_provenance: unknown;
  };
  baseline: { version: string; label: string; metrics: Metrics; mode: string };
  flags: DemoFlag[];
  candidates: Candidate[];
  evaluations: Evaluation[];
  release: {
    active_version: string;
    previous_version: string | null;
    generation: number;
    job_id: string | null;
    previous_job_id?: string | null;
  };
  activity: JsonObject[];
  live_available: boolean;
}
interface EvidenceDocument {
  document_id: string;
  name: string;
  kind: string;
  text: string;
  original_available: boolean;
}
interface EvidenceField {
  field: string;
  label: string;
  baseline: unknown;
  candidate: unknown;
  expected: unknown;
  baseline_correct: boolean | null;
  candidate_correct: boolean | null;
  citation: { document: string; page: number; quote: string } | null;
}
interface CaseEvidence {
  claim_id: string;
  job_id: string | null;
  flag: DemoFlag | null;
  documents: EvidenceDocument[];
  fields: EvidenceField[];
  baseline_amount: string | null;
  candidate_amount: string | null;
  expected_amount: string | null;
}
interface Props {
  user: AppUser;
  preferences: PreferencesController;
  command: Command;
  busy: boolean;
  refresh: number;
  homeVersion: number;
  onAdvanced: () => void;
}
const stages: {
  id: Stage;
  label: string;
  detail: string;
  icon: typeof Flag;
}[] = [
  {
    id: "flags",
    label: "Flags",
    detail: "Understand the evidence",
    icon: Flag,
  },
  {
    id: "improve",
    label: "Improve",
    detail: "Prepare a candidate",
    icon: SlidersHorizontal,
  },
  {
    id: "evaluate",
    label: "Evaluate",
    detail: "Check all 20 cases",
    icon: FlaskConical,
  },
  {
    id: "releases",
    label: "Releases",
    detail: "Activate in the demo",
    icon: Rocket,
  },
];
const defaultNote =
  "Use the prepared v3 extraction instructions to address the three reported training cases, then compare every case with the reviewed references.";
const percentage = (value: unknown) =>
  typeof value === "number" && Number.isFinite(value)
    ? `${(value * 100).toFixed(1)}%`
    : "Unavailable";
function valueLabel(value: unknown): string {
  if (value === null || value === undefined || value === "")
    return "Not established";
  if (typeof value === "boolean") return value ? "Yes" : "No";
  if (Array.isArray(value))
    return value.length ? value.map(valueLabel).join(", ") : "None";
  if (typeof value === "object")
    return Object.entries(object(value))
      .map(([key, item]) => `${human(key)}: ${valueLabel(item)}`)
      .join(" · ");
  return String(value);
}
function extractionValue(value: unknown, correct: boolean | null): string {
  return value === null && correct === true
    ? "Not present in source"
    : valueLabel(value);
}
function provenanceLabel(value: unknown): string {
  return typeof value === "string" ? value : valueLabel(value);
}
function releaseLabel(version: string, data: Overview) {
  return (
    data.candidates.find((candidate) => candidate.candidate_id === version)
      ?.label ||
    (version === data.baseline.version || version === "historical-azure-v1"
      ? "Historical v1"
      : version)
  );
}

export default function MaintenanceWorkspace({
  preferences,
  command,
  busy,
  refresh,
  homeVersion,
  onAdvanced,
}: Props) {
  const saved = object(preferences.value.panel_context);
  const [stage, setStage] = useState<Stage>(
    stages.some((item) => item.id === saved.maintenance_stage)
      ? (saved.maintenance_stage as Stage)
      : "flags",
  );
  const [claimId, setClaimId] = useState(
    textValue(saved.maintenance_claim_id, "C-0911"),
  );
  const [candidateId, setCandidateId] = useState(
    textValue(saved.maintenance_candidate_id, ""),
  );
  const [jobId, setJobId] = useState(textValue(saved.maintenance_job_id, ""));
  const [label, setLabel] = useState(
    textValue(saved.maintenance_label, "Prepared v3"),
  );
  const [changeNote, setChangeNote] = useState(defaultNote);
  const [addendum, setAddendum] = useState("");
  const [mode, setMode] = useState<"replay" | "live">("replay");
  const [localRefresh, setLocalRefresh] = useState(0);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const overview = useResource<Overview>(
    "maintenance",
    {},
    true,
    refresh + localRefresh,
  );
  const data = overview.data;
  const flags = data?.flags || [];
  const candidates = data?.candidates || [];
  const evaluations = data?.evaluations || [];
  const candidate = candidateId
    ? candidates.find((item) => item.candidate_id === candidateId)
    : candidates[0];
  const replayAllowed = candidate
    ? (candidate.replay_compatible ?? !candidate.prompt_addendum)
    : false;
  const evaluation =
    evaluations.find((item) => item.job_id === jobId) ||
    evaluations.find((item) => item.candidate_id === candidate?.candidate_id);
  const report = flags.find((item) => item.claim_id === claimId) || flags[0];
  const [investigationNote, setInvestigationNote] = useState("");
  const running = evaluations.some((item) => item.state === "Running");
  const previousHome = useRef(homeVersion);
  useEffect(() => {
    if (previousHome.current !== homeVersion) {
      previousHome.current = homeVersion;
      setStage("flags");
    }
  }, [homeVersion]);
  useEffect(() => {
    preferences.merge("panel_context", {
      maintenance_stage: stage,
      maintenance_claim_id: claimId,
      maintenance_candidate_id: candidateId,
      maintenance_job_id: jobId,
      maintenance_label: label,
    });
  }, [stage, claimId, candidateId, jobId, label]);
  useEffect(() => {
    setInvestigationNote(report?.resolution_note || report?.note || "");
  }, [report?.flag_id, report?.note, report?.resolution_note]);
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(
      () => setLocalRefresh((value) => value + 1),
      1500,
    );
    return () => window.clearInterval(timer);
  }, [running]);
  useEffect(() => {
    if (
      (candidate?.prompt_addendum || candidate?.replay_compatible === false) &&
      data?.live_available
    )
      setMode("live");
    else if (!data?.live_available) setMode("replay");
  }, [
    candidate?.candidate_id,
    candidate?.replay_compatible,
    data?.live_available,
  ]);
  async function act<T = JsonObject>(
    route: string,
    body: JsonObject,
    message: string,
  ): Promise<T | undefined> {
    setError("");
    setNotice("");
    try {
      const result = await command<T>(`maintenance/${route}`, body);
      setLocalRefresh((value) => value + 1);
      setNotice(message);
      return result;
    } catch (failure) {
      setError(safeError(failure));
      return undefined;
    }
  }
  const refreshState = () => {
    setError("");
    setLocalRefresh((value) => value + 1);
  };
  async function publish() {
    const result = await act<Candidate>(
      "candidate",
      {
        label: label.trim(),
        change_note: changeNote.trim(),
        prompt_addendum: addendum,
      },
      "Candidate published. Its instructions are saved for evaluation.",
    );
    if (result) {
      setCandidateId(result.candidate_id);
      setJobId("");
      setStage("evaluate");
    }
  }
  async function evaluate() {
    if (!candidate) return;
    const result = await act<Evaluation>(
      "evaluate",
      { candidate_id: candidate.candidate_id, mode },
      mode === "replay"
        ? "Recorded replay loaded. No new model execution was made."
        : "Live evaluation started. Results will update here.",
    );
    if (result) setJobId(result.job_id);
  }
  const pass = evaluation?.state === "Completed" && evaluation.passed;
  const evaluationActive = Boolean(
    evaluation &&
    data?.release.active_version === evaluation.candidate_id &&
    data.release.job_id === evaluation.job_id,
  );
  return (
    <main
      className="maintenance-workspace"
      aria-label="AI maintenance workspace"
    >
      <div className="maintenance-content">
        <header className="maintenance-heading">
          <div>
            <div className="maintenance-eyebrow">
              <span className="maintenance-dot" />
              Training demo · 20 cases
            </div>
            <h1>AI maintenance</h1>
            <p>Follow a report from source evidence to a checked release.</p>
          </div>
          <button className="button subtle" onClick={onAdvanced}>
            Advanced tools
            <ArrowRight />
          </button>
        </header>
        <div className="maintenance-scope">
          <Layers3 />
          <span>
            A frozen training set with developer-reviewed fictional references.
            Reports are seeded for this demo; recorded replays show retained
            results.
          </span>
          {data && (
            <span className="maintenance-active">
              Active in demo{" "}
              <strong>{releaseLabel(data.release.active_version, data)}</strong>
            </span>
          )}
        </div>
        <nav className="maintenance-stages" aria-label="Maintenance stages">
          {stages.map((item, index) => (
            <button
              key={item.id}
              aria-current={stage === item.id ? "step" : undefined}
              className={stage === item.id ? "is-active" : ""}
              onClick={() => {
                setStage(item.id);
                setError("");
                setNotice("");
              }}
            >
              <span className="maintenance-step-number">{index + 1}</span>
              <item.icon />
              <span>
                <strong>
                  {item.label}
                  {item.id === "flags" && flags.length > 0 && (
                    <small>{flags.length}</small>
                  )}
                </strong>
                <em>{item.detail}</em>
              </span>
              <ChevronRight className="maintenance-step-arrow" />
            </button>
          ))}
        </nav>
        {(overview.error || error) && (
          <div className="maintenance-alert" role="alert">
            <span>{error || overview.error}</span>
            <button className="button" disabled={busy} onClick={refreshState}>
              Refresh and retry
              <RefreshCw />
            </button>
          </div>
        )}
        {notice && (
          <div className="maintenance-notice" role="status">
            <CheckCircle2 />
            <span>{notice}</span>
          </div>
        )}
        {!data ? (
          <div className="maintenance-empty" role="status">
            <RefreshCw />
            <h2>
              {overview.error
                ? "Training demo unavailable"
                : "Opening the training demo…"}
            </h2>
            <p>
              {overview.error
                ? "Refresh to try loading the frozen evidence again."
                : "Loading reports, versions and recorded results."}
            </p>
          </div>
        ) : (
          <>
            {stage === "flags" && (
              <>
                <div className="maintenance-section-heading">
                  <div>
                    <h2>Start with the reports</h2>
                    <p>
                      Three known differences in the historical version, each
                      linked to its evidence.
                    </p>
                  </div>
                  <span className="maintenance-tag">Seeded reports</span>
                </div>
                {!flags.length ? (
                  <div className="maintenance-empty maintenance-seed">
                    <div className="maintenance-empty-icon">
                      <Flag />
                    </div>
                    <h2>A focused investigation, ready to begin</h2>
                    <p>
                      Load three demonstration reports for C-0911, C-0916 and
                      C-0927. The twenty training cases and historical baseline
                      are already frozen.
                    </p>
                    <button
                      className="button primary"
                      disabled={busy}
                      onClick={() =>
                        act(
                          "seed",
                          {},
                          "Three seeded reports are ready to investigate.",
                        )
                      }
                    >
                      Seed 3 demo reports
                      <ArrowRight />
                    </button>
                    <small>
                      These reports are created explicitly for rehearsal.
                    </small>
                  </div>
                ) : (
                  <div className="maintenance-investigation">
                    <aside
                      className="maintenance-reports"
                      aria-label="Seeded reports"
                    >
                      {flags.map((item) => (
                        <button
                          className={`maintenance-report ${report?.flag_id === item.flag_id ? "is-selected" : ""}`}
                          key={item.flag_id}
                          onClick={() => setClaimId(item.claim_id)}
                        >
                          <span className="maintenance-report-top">
                            <strong>{item.claim_id}</strong>
                            <span className="maintenance-tag">
                              {human(item.state)}
                            </span>
                          </span>
                          <h3>{item.title}</h3>
                          <p>{item.note}</p>
                          <span className="maintenance-report-bottom">
                            {human(item.root_cause)}
                            <ArrowRight />
                          </span>
                        </button>
                      ))}
                      <div className="maintenance-queue-note">
                        <History />
                        <span>
                          The baseline gets 17 of 20 amounts right. Investigate
                          the three differences, then check the complete set.
                        </span>
                      </div>
                    </aside>
                    <section className="maintenance-investigation-detail">
                      {report && (
                        <>
                          <div className="maintenance-report-heading">
                            <div>
                              <span className="maintenance-eyebrow">
                                {report.claim_id} · Seeded report
                              </span>
                              <h2>{report.title}</h2>
                              <p>{human(report.root_cause)}</p>
                            </div>
                            <span className="maintenance-tag">
                              {human(report.state)}
                            </span>
                          </div>
                          <label className="maintenance-field">
                            Investigation note
                            <textarea
                              aria-label="Investigation note"
                              rows={2}
                              value={investigationNote}
                              onChange={(event) =>
                                setInvestigationNote(event.target.value)
                              }
                              maxLength={1200}
                            />
                          </label>
                          <div className="maintenance-actions">
                            <button
                              className="button"
                              disabled={busy || !investigationNote.trim()}
                              onClick={() =>
                                act(
                                  "flag",
                                  {
                                    flag_id: report.flag_id,
                                    state:
                                      report.state === "New"
                                        ? "Investigating"
                                        : report.state,
                                    note: investigationNote,
                                  },
                                  "Investigation note saved for this report.",
                                )
                              }
                            >
                              {report.state === "New"
                                ? "Start investigating"
                                : "Save investigation note"}
                            </button>
                            {report.state === "Investigating" && (
                              <button
                                className="button"
                                disabled={busy || !investigationNote.trim()}
                                onClick={() =>
                                  act(
                                    "flag",
                                    {
                                      flag_id: report.flag_id,
                                      state: "Fixing",
                                      note: investigationNote,
                                    },
                                    "The report is now marked as a fix in progress.",
                                  )
                                }
                              >
                                Mark fix in progress
                              </button>
                            )}
                            {report.state === "Fixing" && (
                              <button
                                className="button"
                                disabled={
                                  busy || !pass || !investigationNote.trim()
                                }
                                onClick={() =>
                                  act(
                                    "flag",
                                    {
                                      flag_id: report.flag_id,
                                      state: "Verified",
                                      note: investigationNote,
                                    },
                                    "The report is verified after the passing training check.",
                                  )
                                }
                              >
                                Mark report verified
                              </button>
                            )}
                            <button
                              className="button primary"
                              onClick={() => setStage("improve")}
                            >
                              Continue to Improve
                              <ArrowRight />
                            </button>
                          </div>
                          <CaseComparison
                            key={report.claim_id}
                            claimId={report.claim_id}
                            jobId={data.release.job_id || undefined}
                            contextLabel={`Active in demo: ${releaseLabel(data.release.active_version, data)}`}
                            preferences={preferences}
                            refresh={refresh + localRefresh}
                          />
                        </>
                      )}
                    </section>
                  </div>
                )}
              </>
            )}
            {stage === "improve" && (
              <>
                <div className="maintenance-section-heading">
                  <div>
                    <h2>Prepare the next version</h2>
                    <p>
                      Describe the change, publish it, then check it against all
                      twenty reviewed cases.
                    </p>
                  </div>
                  <span className="maintenance-tag">Candidate version</span>
                </div>
                <div className="maintenance-improve-grid">
                  <section className="maintenance-card">
                    <div className="maintenance-card-heading">
                      <span className="maintenance-card-icon">
                        <SlidersHorizontal />
                      </span>
                      <div>
                        <h3>Prepared v3 instructions</h3>
                        <p>
                          A ready-to-evaluate change for this training demo.
                        </p>
                      </div>
                    </div>
                    <p className="maintenance-body-copy">
                      The prepared version includes the retained v3 extraction
                      instructions. Publish it as provided to compare its
                      recorded results with the historical v1 baseline.
                    </p>
                    <label className="maintenance-field">
                      Candidate label
                      <input
                        value={label}
                        onChange={(event) => setLabel(event.target.value)}
                        maxLength={120}
                      />
                    </label>
                    <label className="maintenance-field">
                      Change note
                      <textarea
                        rows={4}
                        aria-label="Change note"
                        value={changeNote}
                        onChange={(event) => setChangeNote(event.target.value)}
                        maxLength={2000}
                      />
                    </label>
                    <label className="maintenance-field">
                      Additional extraction instructions{" "}
                      <span>Optional · requires live evaluation</span>
                      <textarea
                        rows={4}
                        aria-label="Additional extraction instructions"
                        value={addendum}
                        onChange={(event) => setAddendum(event.target.value)}
                        maxLength={4000}
                        placeholder="Leave empty to evaluate the prepared version with a recorded replay."
                      />
                    </label>
                    {addendum.trim() && (
                      <p className="maintenance-callout">
                        These edited instructions need a live evaluation.
                        Recorded results describe the prepared version only.
                        {!data.live_available &&
                          " Live evaluation is disabled on this host."}
                      </p>
                    )}
                    <div className="maintenance-actions">
                      <button
                        className="button primary"
                        disabled={busy || !label.trim() || !changeNote.trim()}
                        onClick={publish}
                      >
                        Publish candidate
                        <ArrowRight />
                      </button>
                      <span className="maintenance-fine-print">
                        Published versions are kept with their evaluation
                        history.
                      </span>
                    </div>
                  </section>
                  <aside className="maintenance-improve-aside">
                    <section className="maintenance-card maintenance-guidance">
                      <span className="maintenance-eyebrow">
                        Investigation context
                      </span>
                      <h3>Evidence before changes</h3>
                      <p>
                        Use the original source and reviewed facts to understand
                        each difference. Expected facts are developer-reviewed
                        fictional references, checked against the source.
                      </p>
                      {flags.map((item) => (
                        <button
                          key={item.flag_id}
                          className="maintenance-context-report"
                          onClick={() => {
                            setClaimId(item.claim_id);
                            setStage("flags");
                          }}
                        >
                          <Flag />
                          <span>
                            <strong>{item.claim_id}</strong>
                            <small>{item.title}</small>
                          </span>
                          <ChevronRight />
                        </button>
                      ))}
                      {!flags.length && (
                        <button
                          className="button"
                          onClick={() => setStage("flags")}
                        >
                          Open reports
                          <ArrowLeft />
                        </button>
                      )}
                    </section>
                    <section className="maintenance-card">
                      <h3>
                        Published candidates{" "}
                        <span className="maintenance-count">
                          {candidates.length}
                        </span>
                      </h3>
                      {!candidates.length ? (
                        <p className="maintenance-body-copy">
                          Your first published version will appear here.
                        </p>
                      ) : (
                        candidates.map((item) => (
                          <button
                            key={item.candidate_id}
                            className="maintenance-version-row"
                            onClick={() => {
                              setCandidateId(item.candidate_id);
                              setJobId("");
                              setStage("evaluate");
                            }}
                          >
                            <span>
                              <strong>{item.label}</strong>
                              <small>
                                {item.prompt_addendum
                                  ? "Edited instructions · live evaluation"
                                  : "Prepared instructions · replay available"}
                              </small>
                            </span>
                            <ArrowRight />
                          </button>
                        ))
                      )}
                    </section>
                  </aside>
                </div>
              </>
            )}
            {stage === "evaluate" && (
              <>
                <div className="maintenance-section-heading">
                  <div>
                    <h2>Check the complete training set</h2>
                    <p>
                      Compare amount correctness and reviewed extraction facts
                      with historical v1.
                    </p>
                  </div>
                  <span className="maintenance-tag">
                    20 exposed training cases
                  </span>
                </div>
                {!candidate ? (
                  <div className="maintenance-empty">
                    <FlaskConical />
                    <h2>Publish a candidate first</h2>
                    <p>
                      A saved candidate keeps the instructions and results
                      together.
                    </p>
                    <button
                      className="button primary"
                      onClick={() => setStage("improve")}
                    >
                      Prepare a candidate
                      <ArrowRight />
                    </button>
                  </div>
                ) : (
                  <>
                    <section className="maintenance-card maintenance-evaluation-controls">
                      <div className="maintenance-candidate-select">
                        <label className="maintenance-field">
                          Candidate to evaluate
                          <select
                            aria-label="Candidate to evaluate"
                            value={candidate.candidate_id}
                            onChange={(event) => {
                              setCandidateId(event.target.value);
                              setJobId("");
                            }}
                          >
                            {candidates.map((item) => (
                              <option
                                key={item.candidate_id}
                                value={item.candidate_id}
                              >
                                {item.label}
                              </option>
                            ))}
                          </select>
                        </label>
                        <p>{candidate.change_note}</p>
                      </div>
                      <div
                        className="maintenance-modes"
                        role="radiogroup"
                        aria-label="Evaluation mode"
                      >
                        <button
                          role="radio"
                          aria-checked={mode === "replay"}
                          disabled={!replayAllowed}
                          className={mode === "replay" ? "is-selected" : ""}
                          onClick={() => setMode("replay")}
                        >
                          <History />
                          <span>
                            <strong>Recorded replay</strong>
                            <small>Retained results · no model calls</small>
                          </span>
                          {mode === "replay" && <Check />}
                        </button>
                        <button
                          role="radio"
                          aria-checked={mode === "live"}
                          disabled={!data.live_available}
                          className={mode === "live" ? "is-selected" : ""}
                          onClick={() => setMode("live")}
                        >
                          <Play />
                          <span>
                            <strong>Live evaluation</strong>
                            <small>
                              {data.live_available
                                ? "Run the model on all 20 cases"
                                : "Not enabled on this host"}
                            </small>
                          </span>
                          {mode === "live" && <Check />}
                        </button>
                      </div>
                      {!replayAllowed && (
                        <p className="maintenance-callout">
                          This version differs from the recorded prepared
                          instructions. Its results must come from live
                          evaluation.
                        </p>
                      )}
                      <div className="maintenance-actions">
                        <button
                          className="button primary"
                          disabled={
                            busy ||
                            running ||
                            (mode === "replay" && !replayAllowed) ||
                            (mode === "live" && !data.live_available)
                          }
                          onClick={evaluate}
                        >
                          {running
                            ? "Evaluation running…"
                            : mode === "replay"
                              ? "Run recorded replay"
                              : "Run live evaluation"}
                          {running ? <RefreshCw /> : <Play />}
                        </button>
                        <span className="maintenance-fine-print">
                          {mode === "replay"
                            ? "Historical evidence, presented as recorded."
                            : "New measurements and actual model usage will be recorded."}
                        </span>
                      </div>
                    </section>
                    {evaluation && (
                      <section
                        className="maintenance-evaluation-result"
                        aria-label="Evaluation result"
                      >
                        <div className="maintenance-section-heading">
                          <div>
                            <div className="maintenance-eyebrow">
                              {evaluation.mode === "replay"
                                ? "Recorded replay"
                                : "Live evaluation"}{" "}
                              · {human(evaluation.state)}
                            </div>
                            <h2>
                              {evaluation.state === "Running"
                                ? "Checking the twenty cases…"
                                : evaluation.state === "Completed"
                                  ? evaluation.passed
                                    ? "The candidate passed this training check"
                                    : "Review the remaining differences"
                                  : "Evaluation needs attention"}
                            </h2>
                          </div>
                          {pass && (
                            <button
                              className="button primary"
                              onClick={() => setStage("releases")}
                            >
                              Review release
                              <ArrowRight />
                            </button>
                          )}
                        </div>
                        {evaluation.state !== "Running" &&
                        typeof evaluation.result?.metrics?.total_cases ===
                          "number" ? (
                          <>
                            <MetricsComparison
                              baseline={data.baseline.metrics}
                              candidate={evaluation.result.metrics}
                              candidateLabel={
                                candidates.find(
                                  (item) =>
                                    item.candidate_id ===
                                    evaluation.candidate_id,
                                )?.label || "Candidate"
                              }
                            />
                            <ExecutionMeasurement evaluation={evaluation} />
                            <details className="maintenance-reference-details">
                              <summary>
                                How these measurements are judged
                              </summary>
                              <p>
                                Amount accuracy compares exact final amounts
                                with checked entitlements. Field precision and
                                recall use non-empty, developer-reviewed
                                fictional facts; unknown references do not count
                                as known facts. These twenty exposed training
                                cases do not establish accuracy on unseen
                                claims.
                              </p>
                              <p>
                                Reference provenance:{" "}
                                {provenanceLabel(
                                  data.dataset.field_label_provenance,
                                )}
                              </p>
                            </details>
                            <div className="maintenance-case-heading">
                              <div>
                                <h3>Compare a case with its source</h3>
                                <p>
                                  Read the original alongside both extractions
                                  and the reviewed reference.
                                </p>
                              </div>
                              <label className="maintenance-field">
                                Training case
                                <select
                                  aria-label="Training case"
                                  value={claimId}
                                  onChange={(event) =>
                                    setClaimId(event.target.value)
                                  }
                                >
                                  {Array.from(
                                    new Set([
                                      ...(evaluation.result.cases || []).map(
                                        (item) => textValue(item.claim_id, ""),
                                      ),
                                      ...flags.map((item) => item.claim_id),
                                      claimId,
                                    ]),
                                  )
                                    .filter(Boolean)
                                    .sort()
                                    .map((id) => (
                                      <option key={id}>{id}</option>
                                    ))}
                                </select>
                              </label>
                            </div>
                            <CaseComparison
                              key={`${claimId}:${evaluation.job_id}`}
                              claimId={claimId}
                              jobId={evaluation.job_id}
                              preferences={preferences}
                              refresh={refresh + localRefresh}
                            />
                          </>
                        ) : (
                          <div
                            className="maintenance-card maintenance-job-state"
                            role="status"
                          >
                            <RefreshCw />
                            <p>
                              {evaluation.state === "Running"
                                ? "The result will appear here when every case is checked. You can leave this page and return."
                                : evaluation.state === "OutcomeUnknown"
                                  ? "The execution outcome is uncertain. Check the saved operation outcome before starting another evaluation."
                                  : "The evaluation did not complete. Inspect the recorded outcome before trying again."}
                            </p>
                            <button
                              className="button"
                              disabled={busy}
                              onClick={refreshState}
                            >
                              Check current result
                              <RefreshCw />
                            </button>
                          </div>
                        )}
                      </section>
                    )}
                    {evaluations.length > 1 && (
                      <details className="maintenance-reference-details">
                        <summary>
                          Evaluation history · {evaluations.length}
                        </summary>
                        {evaluations.map((item) => (
                          <button
                            className="maintenance-version-row"
                            key={item.job_id}
                            onClick={() => {
                              setJobId(item.job_id);
                              setCandidateId(item.candidate_id);
                            }}
                          >
                            <span>
                              <strong>
                                {candidates.find(
                                  (value) =>
                                    value.candidate_id === item.candidate_id,
                                )?.label || "Candidate"}{" "}
                                · {human(item.state)}
                              </strong>
                              <small>
                                {item.mode === "replay"
                                  ? "Recorded replay"
                                  : "Live evaluation"}{" "}
                                · {date(item.created_at)}
                              </small>
                            </span>
                            <ArrowRight />
                          </button>
                        ))}
                      </details>
                    )}
                  </>
                )}
              </>
            )}
            {stage === "releases" && (
              <>
                <div className="maintenance-section-heading">
                  <div>
                    <h2>A deliberate demo release</h2>
                    <p>
                      Activate a checked candidate, with a previous version
                      available to restore.
                    </p>
                  </div>
                  <span className="maintenance-tag">Training demo only</span>
                </div>
                <div className="maintenance-release-grid">
                  <section className="maintenance-card maintenance-active-card">
                    <span className="maintenance-eyebrow">
                      <span className="maintenance-dot" />
                      Active in this demo
                    </span>
                    <h2>{releaseLabel(data.release.active_version, data)}</h2>
                    <p>
                      Used by the isolated twenty-case maintenance
                      demonstration.
                    </p>
                    <div className="maintenance-release-facts">
                      <div>
                        <span>Previous version</span>
                        <strong>
                          {data.release.previous_version
                            ? releaseLabel(data.release.previous_version, data)
                            : "No previous release"}
                        </strong>
                      </div>
                      <div>
                        <span>Release revision</span>
                        <strong>{data.release.generation}</strong>
                      </div>
                    </div>
                    <button
                      className="button"
                      disabled={busy || !data.release.previous_version}
                      onClick={() =>
                        act(
                          "rollback",
                          { expected_generation: data.release.generation },
                          "The previous demo version has been restored.",
                        )
                      }
                    >
                      Restore previous version
                      <ArrowDownLeft />
                    </button>
                  </section>
                  <section className="maintenance-card maintenance-release-candidate">
                    <div className="maintenance-card-heading">
                      <span className="maintenance-card-icon">
                        <Rocket />
                      </span>
                      <div>
                        <h3>Ready for activation</h3>
                        <p>
                          Demo target: at least 99% amount accuracy, field
                          precision and field recall, with no failed cases.
                        </p>
                      </div>
                    </div>
                    {evaluation ? (
                      <>
                        <h2>
                          {candidates.find(
                            (item) =>
                              item.candidate_id === evaluation.candidate_id,
                          )?.label || "Candidate"}
                        </h2>
                        <p className="maintenance-body-copy">
                          {evaluation.mode === "replay"
                            ? "Recorded replay"
                            : "Live evaluation"}{" "}
                          · {human(evaluation.state)}
                          {pass ? " · Passed" : ""}
                        </p>
                        {evaluation.result?.metrics && (
                          <div className="maintenance-release-score">
                            <strong>
                              {evaluation.result.metrics.correct_amounts} /{" "}
                              {evaluation.result.metrics.total_cases}
                            </strong>
                            <span>amounts correct on the training set</span>
                          </div>
                        )}
                        <button
                          className="button primary"
                          disabled={busy || !pass || evaluationActive}
                          onClick={() =>
                            act(
                              "activate",
                              {
                                job_id: evaluation.job_id,
                                expected_generation: data.release.generation,
                              },
                              "Candidate activated in the training demo.",
                            )
                          }
                        >
                          {evaluationActive
                            ? "Active in demo"
                            : "Activate in demo"}
                          <Rocket />
                        </button>
                        {!pass && (
                          <p className="maintenance-fine-print">
                            Complete a passing evaluation before activation.
                          </p>
                        )}
                      </>
                    ) : (
                      <>
                        <p className="maintenance-body-copy">
                          Your checked candidate will appear here after
                          evaluation.
                        </p>
                        <button
                          className="button"
                          onClick={() => setStage("evaluate")}
                        >
                          Open Evaluate
                          <ArrowRight />
                        </button>
                      </>
                    )}
                  </section>
                </div>
                <div className="maintenance-demo-boundary">
                  <Layers3 />
                  <div>
                    <strong>
                      A safe place to rehearse the maintenance journey
                    </strong>
                    <p>
                      Activation changes this training demo. Finance claims and
                      shared intake keep their own processing and review
                      history.
                    </p>
                  </div>
                </div>
                <section className="maintenance-card maintenance-activity">
                  <div className="maintenance-card-heading">
                    <History />
                    <h3>Demo activity</h3>
                  </div>
                  {!data.activity.length ? (
                    <p className="maintenance-body-copy">
                      Seed reports to begin the recorded journey.
                    </p>
                  ) : (
                    data.activity.slice(0, 8).map((item, index) => (
                      <div
                        className="maintenance-activity-row"
                        key={`${String(item.created_at)}:${index}`}
                      >
                        <span>{human(item.kind)}</span>
                        <time>{date(item.created_at)}</time>
                      </div>
                    ))
                  )}
                </section>
                <div className="maintenance-reset">
                  <div>
                    <strong>Rehearse from the beginning</strong>
                    <p>
                      Clear seeded reports and restore historical v1. Published
                      candidates and evaluations remain in history.
                    </p>
                  </div>
                  <button
                    className="button"
                    disabled={busy}
                    onClick={async () => {
                      const result = await act(
                        "reset",
                        {},
                        "Demo reset. Seed the reports to rehearse again.",
                      );
                      if (result) setStage("flags");
                    }}
                  >
                    Reset demo
                    <RefreshCw />
                  </button>
                </div>
              </>
            )}
          </>
        )}
      </div>
    </main>
  );
}

function ExecutionMeasurement({ evaluation }: { evaluation: Evaluation }) {
  const usage = evaluation.result?.usage;
  const pricing = object(usage?.pricing);
  const elapsed = evaluation.result?.elapsed_ms;
  const estimated = usage?.estimated_cost_usd;
  return (
    <div className="maintenance-measurement-note">
      <History />
      <div>
        <strong>
          {evaluation.mode === "replay"
            ? "Recorded results from a retained execution"
            : "Results from this live execution"}
        </strong>
        <p>
          {evaluation.mode === "replay" &&
            "0 new model calls · Historical execution: "}
          Model calls: {valueLabel(usage?.external_calls)} · Input tokens:{" "}
          {valueLabel(usage?.model_input_tokens)} · Output tokens:{" "}
          {valueLabel(usage?.model_output_tokens)} · Elapsed:{" "}
          {typeof elapsed === "number"
            ? `${(elapsed / 1000).toFixed(1)} s`
            : "Unavailable"}
        </p>
        <p>
          Estimated cost:{" "}
          {typeof estimated === "number"
            ? `US$${estimated.toFixed(4)}`
            : "Unavailable"}{" "}
          · Billing: Unavailable
        </p>
        {typeof estimated === "number" && (
          <details>
            <summary>Configured estimate reference</summary>
            <p>
              {valueLabel(pricing.reference)} · Input: US$
              {valueLabel(pricing.input_usd_per_million)} per million tokens ·
              Output: US${valueLabel(pricing.output_usd_per_million)} per
              million tokens.
              {evaluation.mode === "replay" &&
                " This estimate applies to the historical execution; the replay makes no new model calls."}
            </p>
          </details>
        )}
        <p>
          Historical v1 token usage, cost and elapsed time are unavailable for
          this training subset.
        </p>
      </div>
    </div>
  );
}

function MetricsComparison({
  baseline,
  candidate,
  candidateLabel,
}: {
  baseline: Metrics;
  candidate: Metrics;
  candidateLabel: string;
}) {
  return (
    <div
      className="maintenance-metrics"
      role="region"
      aria-label="Baseline and candidate measurements"
    >
      <div className="maintenance-metric-column">
        <span className="maintenance-eyebrow">
          Historical v1 · Recorded baseline
        </span>
        <div className="maintenance-amount-score">
          <strong>
            {baseline.correct_amounts} / {baseline.total_cases}
          </strong>
          <span>{percentage(baseline.amount_accuracy)}</span>
        </div>
        <p>Amounts correct</p>
        <dl>
          <div>
            <dt>Field precision</dt>
            <dd>{percentage(baseline.field_precision)}</dd>
          </div>
          <div>
            <dt>Field recall</dt>
            <dd>{percentage(baseline.field_recall)}</dd>
          </div>
        </dl>
      </div>
      <div className="maintenance-metric-column is-candidate">
        <span className="maintenance-eyebrow">{candidateLabel}</span>
        <div className="maintenance-amount-score">
          <strong>
            {candidate.correct_amounts} / {candidate.total_cases}
          </strong>
          <span>{percentage(candidate.amount_accuracy)}</span>
        </div>
        <p>Amounts correct</p>
        <dl>
          <div>
            <dt>Field precision</dt>
            <dd>{percentage(candidate.field_precision)}</dd>
          </div>
          <div>
            <dt>Field recall</dt>
            <dd>{percentage(candidate.field_recall)}</dd>
          </div>
        </dl>
      </div>
    </div>
  );
}

function CaseComparison({
  claimId,
  jobId,
  contextLabel,
  preferences,
  refresh,
}: {
  claimId: string;
  jobId?: string;
  contextLabel?: string;
  preferences: PreferencesController;
  refresh: number;
}) {
  const [retry, setRetry] = useState(0);
  const resource = useResource<CaseEvidence>(
    "maintenance-case",
    { claim_id: claimId, job_id: jobId },
    true,
    refresh + retry,
  );
  const candidateVisible = Boolean(resource.data?.job_id);
  const saved = object(preferences.value.panel_context);
  const [documentId, setDocumentId] = useState(
    textValue(saved.maintenance_document_id, ""),
  );
  const [view, setView] = useState<"original" | "text">(
    saved.maintenance_document_view === "text" ? "text" : "original",
  );
  const [targetPage, setTargetPage] = useState<number | undefined>();
  const [quote, setQuote] = useState("");
  const [pdf, setPdf] = useState<{ id: string; data: Uint8Array } | null>(null);
  const [pdfError, setPdfError] = useState("");
  const [pdfLoading, setPdfLoading] = useState(false);
  const [pdfRetry, setPdfRetry] = useState(0);
  const documents = resource.data?.documents || [];
  const selected =
    documents.find((item) => item.document_id === documentId) || documents[0];
  const scroll = useRef<HTMLDivElement>(null);
  useEffect(() => {
    preferences.merge("panel_context", {
      maintenance_document_id: documentId,
      maintenance_document_view: view,
    });
  }, [documentId, view]);
  useEffect(() => {
    setPdf(null);
    setPdfError("");
    if (!selected?.original_available || view !== "original") {
      setPdfLoading(false);
      return;
    }
    const controller = new AbortController();
    setPdfLoading(true);
    api
      .maintenanceDocument(claimId, selected.document_id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted)
          setPdf({ id: selected.document_id, data });
      })
      .catch((failure) => {
        if (!controller.signal.aborted && !aborted(failure)) {
          authFailure(failure);
          setPdfError(safeError(failure));
        }
      })
      .finally(() => {
        if (!controller.signal.aborted) setPdfLoading(false);
      });
    return () => controller.abort();
  }, [
    claimId,
    selected?.document_id,
    selected?.original_available,
    view,
    pdfRetry,
  ]);
  function showCitation(field: EvidenceField) {
    if (!field.citation) return;
    const source = documents.find(
      (item) =>
        item.document_id === field.citation?.document ||
        item.name === field.citation?.document,
    );
    if (source) setDocumentId(source.document_id);
    setTargetPage(field.citation.page);
    setQuote(field.citation.quote);
    window.setTimeout(() => {
      const target = scroll.current?.querySelector<HTMLElement>(
        `[data-page="${field.citation?.page}"]`,
      );
      if (target)
        target.scrollIntoView({ block: "nearest", behavior: "smooth" });
    }, 100);
  }
  return (
    <section
      className="maintenance-comparison"
      aria-label={`Source comparison for ${claimId}`}
    >
      <div className="maintenance-comparison-title">
        <h3>Source & extraction</h3>
        <span>
          {claimId}
          {contextLabel && ` · ${contextLabel}`}
          {candidateVisible
            ? " · Evaluated candidate"
            : " · Historical baseline"}
        </span>
      </div>
      {resource.error ? (
        <div className="maintenance-alert" role="alert">
          <span>{resource.error}</span>
          <button
            className="button"
            onClick={() => setRetry((value) => value + 1)}
          >
            Retry comparison
          </button>
        </div>
      ) : !resource.data ? (
        <p className="maintenance-loading" role="status">
          Loading source comparison…
        </p>
      ) : (
        <>
          <div className="maintenance-amounts">
            <div>
              <span>Historical v1</span>
              <strong>{money(resource.data.baseline_amount)}</strong>
            </div>
            <div>
              <span>Candidate</span>
              <strong>
                {candidateVisible
                  ? money(resource.data.candidate_amount)
                  : "Not evaluated"}
              </strong>
            </div>
            <div>
              <span>Checked entitlement</span>
              <strong>{money(resource.data.expected_amount)}</strong>
            </div>
          </div>
          <div className="maintenance-evidence-grid">
            <section
              className="maintenance-source-pane"
              aria-label="Original evidence"
            >
              <div className="maintenance-source-controls">
                <label className="maintenance-field">
                  Source document
                  <select
                    aria-label="Source document"
                    value={selected?.document_id || ""}
                    onChange={(event) => {
                      setDocumentId(event.target.value);
                      setTargetPage(undefined);
                      setQuote("");
                      if (scroll.current) scroll.current.scrollTop = 0;
                    }}
                  >
                    {documents.map((item) => (
                      <option key={item.document_id} value={item.document_id}>
                        {item.name}
                      </option>
                    ))}
                  </select>
                </label>
                <div
                  className="maintenance-source-views"
                  aria-label="Source view"
                >
                  <button
                    aria-pressed={view === "original"}
                    onClick={() => setView("original")}
                  >
                    Original PDF
                  </button>
                  <button
                    aria-pressed={view === "text"}
                    onClick={() => setView("text")}
                  >
                    Extracted text
                  </button>
                </div>
              </div>
              <div className="maintenance-source-caption">
                <FileText />
                <span>
                  {selected
                    ? `${human(selected.kind)} · ${selected.name}`
                    : "No source documents"}
                </span>
                {targetPage && <strong>Page {targetPage}</strong>}
              </div>
              {quote && (
                <blockquote className="maintenance-citation-quote">
                  <strong>Cited source · page {targetPage}</strong>
                  <p>{quote}</p>
                </blockquote>
              )}
              <div
                className="maintenance-source-scroll source-scroll"
                ref={scroll}
              >
                {view === "text" ? (
                  <pre className="maintenance-source-text">
                    {selected?.text ||
                      "Extracted text is unavailable for this source."}
                  </pre>
                ) : !selected?.original_available ? (
                  <div className="maintenance-source-unavailable">
                    <FileText />
                    <p>The original PDF is unavailable for this source.</p>
                    <button className="button" onClick={() => setView("text")}>
                      Read extracted text
                    </button>
                  </div>
                ) : pdfError ? (
                  <div className="maintenance-source-unavailable" role="alert">
                    <p>{pdfError}</p>
                    <button
                      className="button"
                      onClick={() => setPdfRetry((value) => value + 1)}
                    >
                      Retry original PDF
                    </button>
                    <button
                      className="button subtle"
                      onClick={() => setView("text")}
                    >
                      Read extracted text
                    </button>
                  </div>
                ) : pdf && pdf.id === selected.document_id ? (
                  <Suspense
                    fallback={
                      <div
                        className="maintenance-source-unavailable"
                        role="status"
                      >
                        Loading original PDF…
                      </div>
                    }
                  >
                    <OriginalDocument
                      data={pdf.data}
                      name={selected.name}
                      zoom={1}
                      fit
                      targetPage={targetPage}
                      onReady={() => {
                        const target =
                          scroll.current?.querySelector<HTMLElement>(
                            `[data-page="${targetPage}"]`,
                          );
                        target?.scrollIntoView({ block: "nearest" });
                      }}
                      onError={() =>
                        setPdfError(
                          "The original PDF could not be displayed. Retry it or read the extracted text.",
                        )
                      }
                    />
                  </Suspense>
                ) : (
                  <div className="maintenance-source-unavailable" role="status">
                    <RefreshCw />
                    <p>
                      {pdfLoading ? "Loading original PDF…" : "Opening source…"}
                    </p>
                  </div>
                )}
              </div>
            </section>
            <section
              className="maintenance-fields"
              aria-label="Field comparison"
            >
              <div className="maintenance-fields-title">
                <h3>Reviewed extraction facts</h3>
                <p>
                  Compare each value with the source and its reviewed reference.
                </p>
              </div>
              {resource.data.fields.map((field) => (
                <article
                  className="maintenance-field-comparison"
                  key={field.field}
                >
                  <div className="maintenance-field-title">
                    <h4>{field.label || human(field.field)}</h4>
                    {candidateVisible && field.candidate_correct !== null && (
                      <span
                        className={`maintenance-field-status ${field.candidate_correct ? "is-correct" : "is-different"}`}
                      >
                        {field.candidate_correct ? <CheckCircle2 /> : <Flag />}
                        {field.candidate_correct
                          ? "Matches reference"
                          : "Difference"}
                      </span>
                    )}
                  </div>
                  <dl>
                    <div
                      data-correct={
                        field.baseline_correct === false ? "false" : undefined
                      }
                    >
                      <dt>Historical v1</dt>
                      <dd>
                        {extractionValue(
                          field.baseline,
                          field.baseline_correct,
                        )}
                      </dd>
                    </div>
                    <div
                      data-correct={
                        candidateVisible && field.candidate_correct === false
                          ? "false"
                          : undefined
                      }
                    >
                      <dt>Candidate</dt>
                      <dd>
                        {candidateVisible
                          ? extractionValue(
                              field.candidate,
                              field.candidate_correct,
                            )
                          : "Not evaluated"}
                      </dd>
                    </div>
                    <div className="maintenance-expected">
                      <dt>Expected fact</dt>
                      <dd>
                        {field.expected === null
                          ? "Not present in source"
                          : valueLabel(field.expected)}
                      </dd>
                    </div>
                  </dl>
                  {field.citation ? (
                    <button
                      className="maintenance-citation"
                      onClick={() => showCitation(field)}
                    >
                      <FileText />
                      <span>
                        Source · page {field.citation.page}
                        <small>{field.citation.quote}</small>
                      </span>
                      <ArrowLeft />
                    </button>
                  ) : (
                    <p className="maintenance-no-citation">
                      No supporting citation recorded.
                    </p>
                  )}
                </article>
              ))}
            </section>
          </div>
        </>
      )}
    </section>
  );
}
