import { Building2 } from "lucide-react";

export function CompanyMark({ company }: { company: string }) {
  const initials = company
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((word) => word.charAt(0))
    .join("");
  return (
    <span className="company-mark" aria-hidden="true">
      {initials || <Building2 size={22} />}
    </span>
  );
}
