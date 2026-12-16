import type { ReactNode } from "react";

/** Label + control + hint/error. Controls bring their own `id` so the label stays clickable. */
export function Field({ label, htmlFor, required, error, hint, children, className }: { label: string; htmlFor?: string; required?: boolean; error?: string | null; hint?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <div className={`to-field${className ? ` ${className}` : ""}`}>
      <label className="to-field__label" htmlFor={htmlFor}>
        {label}
        {required && <span className="to-field__required" aria-hidden="true"> *</span>}
      </label>
      {children}
      {error ? <p className="to-field__error" role="alert">{error}</p> : hint ? <p className="to-field__hint">{hint}</p> : null}
    </div>
  );
}

/** A titled group inside a long form — keeps 14-field forms scannable. */
export function FormSection({ title, description, children }: { title: string; description?: string; children: ReactNode }) {
  return (
    <fieldset className="to-section">
      <legend className="to-section__title">{title}</legend>
      {description && <p className="to-section__description">{description}</p>}
      <div className="to-form-grid">{children}</div>
    </fieldset>
  );
}
