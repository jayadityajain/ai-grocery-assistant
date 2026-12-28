"use client";

import { useEffect, useRef } from "react";
import { useLarder } from "./store";
import { cls } from "./ui";

/** A popover, so it also shows above an open dialog. */
export function Toast() {
  const { toast, undo, restoreChat, state, live } = useLarder();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = box.current;
    if (!el) return;
    if (el.matches(":popover-open")) el.hidePopover();
    if (toast) el.showPopover();
  }, [toast]);
  return (
    <div
      ref={box}
      popover="manual"
      role="status"
      data-noprint
      className={cls("fixed inset-x-0 bottom-24 top-auto m-auto w-max max-w-[calc(100vw-1.5rem)] rounded-xl px-4 py-2.5 font-medium text-white shadow-lg lg:bottom-28", toast?.bad ? "bg-ink" : "bg-rim-dark")}
    >
      {toast && (
        <span className="flex items-center gap-4">
          <span className="min-w-0 wrap-anywhere">{toast.text}</span>
          {(toast.undo === "chat" || (toast.undo && state?.undo)) && !live && <button type="button" onClick={() => void (toast.undo === "chat" ? restoreChat() : undo())} className="-my-2.5 -mr-2 min-h-11 px-2 font-bold underline underline-offset-4">Undo</button>}
        </span>
      )}
    </div>
  );
}
