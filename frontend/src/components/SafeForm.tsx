import React, { useRef, useState } from "react";

/** Prevent duplicate submissions immediately, including before React re-renders. */
export const SafeForm: React.FC<React.FormHTMLAttributes<HTMLFormElement>> = ({ onSubmit, children, ...props }) => {
  const submitting = useRef(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return <form {...props} aria-busy={busy} onSubmit={async (event) => {
    event.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    setBusy(true);
    setError("");
    try { await onSubmit?.(event); }
    catch (cause: any) { setError(cause?.message || "The request was not completed. Please retry."); }
    finally { submitting.current = false; setBusy(false); }
  }}>
    <fieldset disabled={busy} className="contents">{children}</fieldset>
    {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
    {busy && <span role="status" className="text-xs text-slate-600">Saving…</span>}
  </form>;
};
