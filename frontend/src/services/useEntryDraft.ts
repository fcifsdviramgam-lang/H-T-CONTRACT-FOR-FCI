import { useEffect, useState } from "react";
type DraftValue<T> = T extends string ? string : boolean;

/** Preserve unsaved form values across refresh, partitioned by user and module. */
export function useEntryDraft<T extends string | boolean>(key: string, fallback: T) {
  const [value, setValue] = useState<DraftValue<T>>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem(key) || "null");
      return typeof saved === typeof fallback ? saved as DraftValue<T> : fallback as DraftValue<T>;
    } catch { return fallback as DraftValue<T>; }
  });
  useEffect(() => {
    try { localStorage.setItem(key, JSON.stringify(value)); }
    catch { /* Saving remains available; a failed network save reports queue-storage errors. */ }
  }, [key, value]);
  return [value, setValue] as const;
}
