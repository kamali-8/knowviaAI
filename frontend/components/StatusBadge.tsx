import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  Loader2,
  XCircle,
} from "lucide-react";
import type { DocumentStatus } from "@/lib/types";

interface StatusBadgeProps {
  status: DocumentStatus | string;
}

const STATUS_MAP: Record<
  string,
  { label: string; className: string; icon: "check" | "warn" | "spin" | "fail" | "clock" }
> = {
  processed: {
    label: "Processed",
    className: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: "check",
  },
  processed_with_warnings: {
    label: "Processed (Warnings)",
    className: "bg-amber-50 text-amber-700 border-amber-200",
    icon: "warn",
  },
  processing: {
    label: "Processing",
    className: "bg-brand-50 text-brand-700 border-brand-200",
    icon: "spin",
  },
  uploaded: {
    label: "Uploaded",
    className: "bg-slate-100 text-slate-700 border-slate-200",
    icon: "clock",
  },
  failed: {
    label: "Failed",
    className: "bg-rose-50 text-rose-700 border-rose-200",
    icon: "fail",
  },
};

export function StatusBadge({ status }: StatusBadgeProps) {
  const cfg = STATUS_MAP[status] ?? {
    label: status,
    className: "bg-slate-100 text-slate-600 border-slate-200",
    icon: "clock",
  };

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-medium whitespace-nowrap ${cfg.className}`}
    >
      {cfg.icon === "check" && <CheckCircle2 className="h-3.5 w-3.5" />}
      {cfg.icon === "warn" && <AlertTriangle className="h-3.5 w-3.5" />}
      {cfg.icon === "spin" && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
      {cfg.icon === "fail" && <XCircle className="h-3.5 w-3.5" />}
      {cfg.icon === "clock" && <Clock className="h-3.5 w-3.5" />}
      {cfg.label}
    </span>
  );
}
