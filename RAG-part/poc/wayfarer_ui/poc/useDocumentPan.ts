import { useEffect, useRef, useState, type PointerEvent, type RefObject } from 'react';

interface PanGesture {
  node: HTMLDivElement;
  pointerId: number;
  x: number;
  y: number;
  left: number;
  top: number;
}

/** Mouse dragging belongs to the pane; touch and trackpad keep native scrolling. */
export function useDocumentPan(scroller: RefObject<HTMLDivElement | null>, enabled: boolean) {
  const gesture = useRef<PanGesture | null>(null);
  const [isPanning, setIsPanning] = useState(false);

  function releaseGesture() {
    const active = gesture.current;
    gesture.current = null;
    if (active?.node.hasPointerCapture(active.pointerId)) {
      active.node.releasePointerCapture(active.pointerId);
    }
  }

  useEffect(() => {
    const node = scroller.current;
    const preventDrag = (event: DragEvent) => event.preventDefault();
    if (enabled) node?.addEventListener('dragstart', preventDrag);
    if (!enabled) {
      releaseGesture();
      setIsPanning(false);
    }
    return () => {
      node?.removeEventListener('dragstart', preventDrag);
      releaseGesture();
    };
  }, [scroller, enabled]);

  function onPointerDown(event: PointerEvent<HTMLDivElement>) {
    if (!enabled || event.pointerType !== 'mouse' || !event.isPrimary || event.button !== 0 || gesture.current) return;
    const node = scroller.current;
    if (!node || event.currentTarget !== node) return;
    if (event.target instanceof Element && event.target.closest('a, button, input, select, textarea, [contenteditable="true"]')) return;
    const bounds = node.getBoundingClientRect();
    // Leave the native scrollbars usable even when the hand tool is selected.
    if (event.clientX >= bounds.left + node.clientLeft + node.clientWidth || event.clientY >= bounds.top + node.clientTop + node.clientHeight) return;
    event.preventDefault();
    node.focus({ preventScroll: true });
    node.setPointerCapture(event.pointerId);
    gesture.current = { node, pointerId: event.pointerId, x: event.clientX, y: event.clientY, left: node.scrollLeft, top: node.scrollTop };
    setIsPanning(true);
  }

  function onPointerMove(event: PointerEvent<HTMLDivElement>) {
    const active = gesture.current;
    if (!active || event.pointerId !== active.pointerId) return;
    if (!(event.buttons & 1)) { finishGesture(event); return; }
    event.preventDefault();
    active.node.scrollLeft = active.left + active.x - event.clientX;
    active.node.scrollTop = active.top + active.y - event.clientY;
  }

  function finishGesture(event: PointerEvent<HTMLDivElement>) {
    if (gesture.current?.pointerId !== event.pointerId) return;
    releaseGesture();
    setIsPanning(false);
  }

  return {
    panHandlers: { onPointerDown, onPointerMove, onPointerUp: finishGesture, onPointerCancel: finishGesture, onLostPointerCapture: finishGesture },
    isPanning,
  };
}
