"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState } from "react";

type TooltipCoords = {
  top: number;
  left: number;
  placement: "top" | "bottom";
};

export default function QuestionTranslationTooltip({
  translation,
}: {
  translation?: string | null;
}) {
  const text = translation?.trim() ?? "";
  const [hovered, setHovered] = useState(false);
  const [pinned, setPinned] = useState(false);
  const [coords, setCoords] = useState<TooltipCoords | null>(null);
  const wrapperRef = useRef<HTMLSpanElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const tooltipRef = useRef<HTMLSpanElement>(null);
  const tooltipId = useId();

  const open = hovered || pinned;

  useEffect(() => {
    if (!pinned) return;
    function handlePointerDown(event: PointerEvent) {
      if (
        wrapperRef.current &&
        event.target instanceof Node &&
        !wrapperRef.current.contains(event.target)
      ) {
        setPinned(false);
        setHovered(false);
      }
    }
    function handleKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") {
        setPinned(false);
        setHovered(false);
      }
    }
    document.addEventListener("pointerdown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("pointerdown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [pinned]);

  useLayoutEffect(() => {
    if (!open) return;

    function updatePosition() {
      const button = buttonRef.current;
      const tooltip = tooltipRef.current;
      if (!button || !tooltip) return;

      const rect = button.getBoundingClientRect();
      const tooltipRect = tooltip.getBoundingClientRect();
      const margin = 12;
      const gap = 8;

      const spaceAbove = rect.top - margin;
      const placement: "top" | "bottom" =
        spaceAbove >= tooltipRect.height + gap || rect.bottom + tooltipRect.height + gap > window.innerHeight - margin
          ? "top"
          : "bottom";

      const top =
        placement === "top"
          ? Math.max(margin, rect.top - tooltipRect.height - gap)
          : Math.min(window.innerHeight - tooltipRect.height - margin, rect.bottom + gap);

      const centeredLeft = rect.left + rect.width / 2 - tooltipRect.width / 2;
      const maxLeft = Math.max(margin, window.innerWidth - tooltipRect.width - margin);
      const left = Math.min(Math.max(margin, centeredLeft), maxLeft);

      setCoords({ top, left, placement });
    }

    updatePosition();
    window.addEventListener("scroll", updatePosition, true);
    window.addEventListener("resize", updatePosition);
    return () => {
      window.removeEventListener("scroll", updatePosition, true);
      window.removeEventListener("resize", updatePosition);
    };
  }, [open, text]);

  if (!text) return null;

  return (
    <span
      ref={wrapperRef}
      className="relative ml-1.5 inline-flex items-center align-middle"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      <button
        ref={buttonRef}
        type="button"
        aria-label="Show question translation"
        aria-expanded={open}
        aria-describedby={open ? tooltipId : undefined}
        onClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          setPinned((current) => !current);
        }}
        className={`inline-flex h-5 w-5 items-center justify-center rounded-full border text-xs font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-teal-600 focus-visible:ring-offset-1 ${
          open
            ? "border-teal-600 bg-teal-600 text-white"
            : "border-slate-300 bg-slate-100 text-slate-600 hover:border-teal-600 hover:bg-teal-50 hover:text-teal-800"
        }`}
      >
        ?
      </button>

      {open && (
        <span
          ref={tooltipRef}
          id={tooltipId}
          role="tooltip"
          style={
            coords
              ? { top: `${coords.top}px`, left: `${coords.left}px` }
              : { top: "-9999px", left: "-9999px" }
          }
          className="fixed z-50 w-72 max-w-[calc(100vw-1.5rem)] rounded-xl border border-slate-700/80 bg-slate-900 px-3.5 py-2.5 text-left text-xs font-normal leading-5 text-white shadow-xl whitespace-pre-wrap"
        >
          <span className="mb-1 block text-[10px] font-semibold uppercase tracking-[0.12em] text-teal-300">
            Translation
          </span>
          {text}
        </span>
      )}
    </span>
  );
}
