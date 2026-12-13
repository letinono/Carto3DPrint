import { useEffect, useState, type ReactNode } from "react";
import { ATTRIBUTION, type Filament } from "../api/client";

export function useDebounced<T>(value: T, delayMs: number): T {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), delayMs);
    return () => clearTimeout(t);
  }, [value, delayMs]);
  return v;
}

export function Section({
  title,
  num,
  defaultOpen = false,
  children,
}: {
  title: string;
  num: number;
  defaultOpen?: boolean;
  children: ReactNode;
}) {
  return (
    <details className="section" open={defaultOpen}>
      <summary>
        <span className="num">{num}</span> {title}
      </summary>
      <div className="section-body">{children}</div>
    </details>
  );
}

export function NumberField({
  label,
  value,
  onChange,
  min,
  max,
  step = 0.1,
  unit,
}: {
  label: string;
  value: number;
  onChange: (v: number) => void;
  min?: number;
  max?: number;
  step?: number;
  unit?: string;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      <span className="inline">
        <input
          type="number"
          value={Number.isFinite(value) ? value : ""}
          min={min}
          max={max}
          step={step}
          onChange={(e) => {
            const n = parseFloat(e.target.value);
            if (Number.isFinite(n)) onChange(n);
          }}
        />
        {unit && <small>{unit}</small>}
      </span>
    </label>
  );
}

export function FilamentSelect({
  label,
  value,
  filaments,
  onChange,
  compact = false,
}: {
  label: string;
  value: string;
  filaments: Filament[];
  onChange: (code: string) => void;
  compact?: boolean;
}) {
  const current = filaments.find((f) => f.code === value);
  const select = (
    <span className="inline">
      <i className="swatch" style={{ background: current?.color ?? "transparent" }} />
      <select aria-label={label} value={value} onChange={(e) => onChange(e.target.value)}>
        {!current && <option value={value}>{value || "—"}</option>}
        {filaments.map((f) => (
          <option key={f.code} value={f.code}>
            {f.name} ({f.code})
          </option>
        ))}
      </select>
    </span>
  );
  if (compact) return select;
  return (
    <label className="field">
      <span>{label}</span>
      {select}
    </label>
  );
}

export function Alert({ kind = "error", children }: { kind?: "error" | "warn" | "info"; children: ReactNode }) {
  return (
    <div className={`alert ${kind}`} role={kind === "error" ? "alert" : "status"}>
      {children}
    </div>
  );
}

export function Attribution() {
  return <div className="attribution">{ATTRIBUTION}</div>;
}
