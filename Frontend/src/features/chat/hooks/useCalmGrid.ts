import { useEffect } from "react";

/**
 * While `active`, marks the document root `data-grid-calm="true"`: the background dot-grid fades to a faint
 * texture and stops reacting to the pointer, so nothing moves or glows behind reading text.
 */
export function useCalmGrid(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const root = document.documentElement;
    root.dataset.gridCalm = "true";
    return () => {
      delete root.dataset.gridCalm;
    };
  }, [active]);
}
