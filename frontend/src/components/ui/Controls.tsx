import { Search } from "lucide-react";

export function SearchBar({
  value,
  onChange,
  placeholder = "Search...",
  width,
}: {
  value: string;
  onChange: (val: string) => void;
  placeholder?: string;
  width?: number | string;
}) {
  return (
    <div style={{ position: "relative", width: width ?? "100%" }}>
      <Search
        size={15}
        style={{
          position: "absolute",
          left: 11,
          top: "50%",
          transform: "translateY(-50%)",
          color: "var(--text-muted)",
          pointerEvents: "none",
        }}
      />
      <input
        type="text"
        className="input"
        style={{ paddingLeft: 34 }}
        value={value}
        placeholder={placeholder}
        onChange={(e) => onChange(e.target.value)}
      />
    </div>
  );
}

export function FilterDropdown({
  label,
  value,
  onChange,
  options,
}: {
  label?: string;
  value: string | number;
  onChange: (val: string) => void;
  options: Array<{ value: string | number; label: string }>;
}) {
  return (
    <div>
      {label && <label className="form-label">{label}</label>}
      <select className="select" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
    </div>
  );
}
