import GuidedTour from "./GuidedTour";

type TourStage = "flags" | "improve" | "evaluate" | "releases";

export interface TourStep {
  id: string;
  stage: TourStage;
  anchor?: string;
  title: string;
  body: string;
  hint?: string;
}

/**
 * Ordered guidance for the maintenance journey. The tour only points at real
 * controls and explains them; it never performs an action for the user.
 */
export const TOUR_STEPS: TourStep[] = [
  {
    id: "welcome",
    stage: "flags",
    title: "The maintenance loop",
    body: "Move from historical v1 results to a tested candidate by improving extraction instructions. This tunes prompts; it does not train model weights or switch provider models.",
    hint: "Follow Flags → Improve → Evaluate → Releases. You control every action.",
  },
  {
    id: "seed",
    stage: "flags",
    anchor: "seed",
    title: "Seed demo reports",
    body: "Three reports flag known differences from the historical version.",
    hint: "Click “Seed 3 demo reports” if the list is empty. If reports are already loaded, select Next.",
  },
  {
    id: "stepper",
    stage: "flags",
    anchor: "stepper",
    title: "Move between stages",
    body: "Jump to any stage; actions are recorded in demo history.",
    hint: "Start with the evidence, change the instructions, test, then activate a passing result.",
  },
  {
    id: "reports",
    stage: "flags",
    anchor: "reports",
    title: "Review a report",
    body: "Compare its source, extracted data, and reviewed reference.",
    hint: "Select C-0911 to inspect its evidence. No changes are made until you act.",
  },
  {
    id: "actions",
    stage: "flags",
    anchor: "actions",
    title: "Advance a report",
    body: "Move it from New → Investigating → Fixing. Verification requires a passing evaluation.",
    hint: "Disabled buttons show what’s still needed.",
  },
  {
    id: "addendum",
    stage: "improve",
    anchor: "addendum",
    title: "Add prompt instructions",
    body: "This is where you tune the AI. Example: “Interpret outbound manifest STD 0000 as 00:00 and cite the exact supporting passage.” Prepared v3 already covers this example.",
    hint: "Add before publishing. Edits need live evaluation. If unavailable, leave the add-on blank and use replay.",
  },
  {
    id: "publish",
    stage: "improve",
    anchor: "publish",
    title: "Publish a candidate",
    body: "Publish the prompt with its add-on as a new local candidate—not a model deployment.",
    hint: "Give it a clear label and change note. The note documents your hypothesis; only extraction instructions change the prompt.",
  },
  {
    id: "mode",
    stage: "evaluate",
    anchor: "mode",
    title: "Choose evaluation mode",
    body: "Recorded replay uses saved results with no model calls. Live evaluation runs the model when enabled.",
    hint: "Replay uses saved results for unchanged prompts. Add-ons need live evaluation.",
  },
  {
    id: "run",
    stage: "evaluate",
    anchor: "run",
    title: "Evaluate 20 cases",
    body: "Compare amount accuracy, field precision and recall with historical v1.",
    hint: "Live runs record calls, tokens and time; estimated cost appears when pricing is configured.",
  },
  {
    id: "result",
    stage: "evaluate",
    anchor: "result",
    title: "Review the results",
    body: "Check that the flagged error is fixed and other cases still work. Recorded v1 has 17/20 correct amounts; prepared v3 has 20/20. New edits need their own live results.",
    hint: "If the check fails, return to Improve, revise the instruction and publish another candidate. Passing training results do not prove performance on unseen claims.",
  },
  {
    id: "activate",
    stage: "releases",
    anchor: "activate",
    title: "Activate a candidate",
    body: "Activate only after a passing evaluation. This changes the demo only—not Finance, shared intake, or payments.",
    hint: "Click “Activate in demo” after the candidate passes.",
  },
  {
    id: "verify",
    stage: "releases",
    anchor: "verify",
    title: "Close the flag loop",
    body: "Activation does not close reports. Return to Flags, record the confirming evidence, and mark each applicable fix in progress as verified.",
    hint: "Use Review flags after finishing the tutorial. Verification requires a passing evaluation.",
  },
  {
    id: "rollback",
    stage: "releases",
    anchor: "rollback",
    title: "Rollback or reset",
    body: "Restore the previous version or reset reports to v1. Candidate history stays.",
    hint: "Restore previous version reverses demo activation. Reset demo restarts the rehearsal and keeps candidate history.",
  },
];

const maintenanceSteps = TOUR_STEPS.map(step => ({
  ...step,
  missingHint: step.stage === "evaluate"
    ? "Publish a candidate first to reveal evaluation controls. Run an evaluation to see results. You can continue this overview now."
    : undefined,
}));

export default function MaintenanceTour(props: {
  index: number;
  onIndex: (next: number) => void;
  onClose: () => void;
}) {
  return <GuidedTour {...props} steps={maintenanceSteps} label="Maintenance tour" />;
}
