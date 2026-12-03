import type { ReactNode } from "react";

export interface SlideSpec { key: string; render: (page: string) => ReactNode }

export function Slide({
  title,
  subtitle,
  titleAside,
  headerRight,
  page,
  children,
}: {
  title?: string;
  subtitle?: string;
  titleAside?: ReactNode;
  headerRight?: ReactNode;
  page: string;
  period: string;
  children: ReactNode;
}) {
  return (
    <section className="presentation-slide-print">
      <div
        className="slide-canvas flex flex-col bg-[#f7f7f5] px-8 pb-4 pt-6 text-slate-900"
        style={{ backgroundColor: "#f7f7f5", color: "#0f172a" }}
        data-slide-bg="#f7f7f5"
      >
        <div className="mb-4 flex shrink-0 items-end justify-between gap-6 border-b-2 border-[#252850]/10 pb-3">
          <div className="min-w-0 flex-1">
            {subtitle && <p className="mb-1 text-[14px] font-semibold text-[#9b7a05]">{subtitle}</p>}
            <div className="flex flex-nowrap items-center gap-3.5">
              {title && <h2 className="shrink-0 text-[32px] font-black leading-tight text-[#252850]">{title}</h2>}
              {titleAside}
            </div>
          </div>
          <div className="mb-1.5 flex shrink-0 items-center gap-4">
            {headerRight}
            <span className="h-1.5 w-24 shrink-0 rounded-full bg-[#fed836]" />
          </div>
        </div>
        <div className="flex min-h-0 flex-1 flex-col">{children}</div>
        <div className="mt-2.5 flex shrink-0 items-center justify-end text-[13px] text-slate-400">
          <span className="tabular-nums">{page}</span>
        </div>
      </div>
    </section>
  );
}
