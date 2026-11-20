import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { ArrowLeft, ArrowRight, Check, Lightbulb, X } from "lucide-react";
import "./maintenance-tour.css";

export interface GuidedTourStep {
  id: string;
  anchor?: string;
  title: string;
  body: string;
  hint?: string;
  missingHint?: string;
}

interface Props {
  steps: GuidedTourStep[];
  jumpable?: boolean;
  label: string;
  index: number;
  onIndex: (next: number) => void;
  onClose: () => void;
}

const GAP = 12;
const MARGIN = 12;

export default function GuidedTour({ steps, label, index, onIndex, onClose, jumpable }: Props) {
  const step = steps[Math.min(Math.max(index, 0), steps.length - 1)];
  const [rect, setRect] = useState<DOMRect | null>(null);
  const panel = useRef<HTMLDivElement>(null);
  const [panelSize, setPanelSize] = useState({ width: 340, height: 200 });

  useLayoutEffect(() => {
    if (!step.anchor) {
      setRect(null);
      return;
    }
    let timer = 0;
    let scrolled: HTMLElement | null = null;
    const update = () => {
      const element = document.querySelector(
        `[data-tour="${step.anchor}"]`,
      ) as HTMLElement | null;
      if (element && element !== scrolled) {
        element.scrollIntoView({ block: "center", behavior: "instant" });
        scrolled = element;
      }
      const next = element ? element.getBoundingClientRect() : null;
      setRect((current) => {
        if (!current && !next) return current;
        if (
          current &&
          next &&
          current.top === next.top &&
          current.left === next.left &&
          current.width === next.width &&
          current.height === next.height
        )
          return current;
        return next;
      });
    };
    update();
    const frame = requestAnimationFrame(update);
    // Follow the target while the layout settles (fonts, async data, scroll).
    timer = window.setInterval(update, 350);
    window.addEventListener("scroll", update, true);
    const onResize = () => {
      scrolled = null;
      update();
    };
    window.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(frame);
      window.clearInterval(timer);
      window.removeEventListener("scroll", update, true);
      window.removeEventListener("resize", onResize);
    };
  }, [index, step.anchor]);

  useEffect(() => {
    const node = panel.current;
    if (!node) return;
    setPanelSize({
      width: node.offsetWidth,
      height: node.offsetHeight,
    });
  }, [index, rect]);

  useEffect(() => {
    panel.current?.focus();
  }, []);

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      } else if (event.target instanceof HTMLElement &&
        (event.target.closest("input, textarea, select") || event.target.isContentEditable)) {
        return;
      } else if (event.key === "ArrowRight") {
        onIndex(Math.min(index + 1, steps.length - 1));
      } else if (event.key === "ArrowLeft") {
        onIndex(Math.max(index - 1, 0));
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [index, onIndex, onClose, steps.length]);

  const last = index >= steps.length - 1;

  let position: { top: number; left: number };
  if (rect) {
    const maxTop = Math.max(MARGIN, window.innerHeight - panelSize.height - MARGIN);
    const maxLeft = Math.max(MARGIN, window.innerWidth - panelSize.width - MARGIN);
    const top = Math.min(Math.max(MARGIN, rect.top), maxTop);
    const left = Math.min(Math.max(MARGIN, rect.left), maxLeft);
    // Keep the highlighted control exposed, including tall or edge-aligned targets.
    const candidates = [
      { top, left: rect.right + GAP },
      { top, left: rect.left - GAP - panelSize.width },
      { top: rect.bottom + GAP, left },
      { top: rect.top - GAP - panelSize.height, left },
    ];
    position = candidates.find(candidate =>
      candidate.top >= MARGIN && candidate.top <= maxTop &&
      candidate.left >= MARGIN && candidate.left <= maxLeft,
    ) ?? { top: Math.min(Math.max(MARGIN, rect.bottom + GAP), maxTop), left };

  } else {
    position = {
      top: MARGIN,
      left: Math.max(MARGIN, window.innerWidth - panelSize.width - MARGIN),
    };
  }

  return (
    <>
      {rect && (
        <div
          className="maintenance-tour-spotlight"
          aria-hidden="true"
          style={{
            top: rect.top - 6,
            left: rect.left - 6,
            width: rect.width + 12,
            height: rect.height + 12,
          }}
        />
      )}
      <div
        className="maintenance-tour-panel"
        ref={panel}
        role="dialog"
        aria-modal="false"
        aria-label={label}
        tabIndex={-1}
        style={{ top: position.top, left: position.left }}
      >
        <div className="maintenance-tour-head">
          <span className="maintenance-tour-progress">
            Step {index + 1} of {steps.length}
          </span>
          <button
            className="icon-button"
            aria-label="Close the tour"
            onClick={onClose}
          >
            <X size={15} />
          </button>
        </div>
        {jumpable && <label className="tour-step-picker">Jump to step<select aria-label="Jump to tutorial step" value={index} onChange={event => onIndex(Number(event.target.value))}>{steps.map((item, number) => <option key={item.id} value={number}>{number + 1}. {item.title}</option>)}</select></label>}
        <div aria-live="polite">
          <h2>{step.title}</h2>
          <p>{step.body}</p>
          {step.anchor && !rect && (
            <p className="maintenance-tour-missing">
              {step.missingHint ?? "This control appears when the earlier workflow actions are complete. You can continue the overview or go Back."}
            </p>
          )}
          {step.hint && (
            <div className="maintenance-tour-hint">
              <Lightbulb size={14} />
              <span>{step.hint}</span>
            </div>
          )}
        </div>
        <div className="maintenance-tour-actions">
          <button
            className="button"
            disabled={index === 0}
            onClick={() => onIndex(index - 1)}
          >
            <ArrowLeft size={13} />
            Back
          </button>
          <div className="maintenance-tour-dots" aria-hidden="true">
            {steps.map((item, dot) => (
              <span
                key={item.id}
                className={`maintenance-tour-dot${dot === index ? " is-current" : ""}`}
              />
            ))}
          </div>
          <span className="maintenance-tour-spacer" />
          <button
            className="button primary"
            onClick={() => (last ? onClose() : onIndex(index + 1))}
          >
            {last ? "Finish" : "Next"}
            {last ? <Check size={13} /> : <ArrowRight size={13} />}
          </button>
        </div>
      </div>
    </>
  );
}
