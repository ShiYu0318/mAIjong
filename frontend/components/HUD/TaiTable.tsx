"use client";

import { Search } from "lucide-react";
import { useState } from "react";
import { notWith, TAI_TABLE, type TaiRow, type TaiValues, taiValue } from "@/content/taiTable";
import { taiName, useLocale, useT } from "@/lib/i18n";

/** Every scoring item, grouped by value. `met` marks what the reader's own seat already has;
 * `values` carries a table's house rules. */
export function TaiTable({ met, values }: { met?: Set<string>; values?: TaiValues }) {
  const t = useT();
  const locale = useLocale((s) => s.locale);
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const text = (r: TaiRow) => (locale === "en" ? r.en : r.when);
  const matches = (r: TaiRow) => !q || (/^\d+$/.test(q) ? taiValue(r, values) === Number(q) || r.alt === Number(q)
    : [r.name, taiName(r.id, r.name), text(r)].some((x) => x.toLowerCase().includes(q)));
  const rows = TAI_TABLE.filter(matches);
  const groups = [...new Set(rows.map((r) => taiValue(r, values)))].sort((a, b) => a - b);
  const mine = met ? TAI_TABLE.filter((r) => met.has(r.id)) : [];
  return (
    <div data-tai-table className="flex h-full flex-col gap-3">
      <label className="relative block shrink-0">
        <Search size={16} strokeWidth={2.6} aria-hidden="true" className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-mist" />
        <input type="search" value={query} onChange={(e) => setQuery(e.target.value)} aria-label={t("搜尋台型")}
          placeholder={t("搜尋台型，或輸入台數")} className="w-full rounded-xl border border-white/10 bg-felt-deep py-2 pr-3 pl-9" />
      </label>
      <div className="min-h-0 flex-1 overflow-y-auto pr-1" tabIndex={0} role="region" aria-label={t("台型列表")}>
        {mine.length > 0 && !q && (
          <p data-met className="mb-3 rounded-xl bg-jade/15 px-3 py-2 text-sm ring-1 ring-jade/50">
            <span className="font-black text-jade">{t("你目前符合")}</span>{" "}
            {mine.map((r) => taiName(r.id, r.name)).join(t("、"))}
          </p>
        )}
        {rows.length === 0 && <p className="py-6 text-center text-mist">{t("沒有符合的台型。")}</p>}
        {groups.map((n) => (
          <section key={n} className="mb-4">
            <h3 className="mb-1.5 font-display text-lg font-black text-gold">{t("{n} 台", { n })}</h3>
            <ul className="space-y-1.5">
              {rows.filter((r) => taiValue(r, values) === n).map((r) => {
                const without = notWith(r);
                return (
                  <li key={r.id} data-tai={r.id} className={`rounded-xl px-3 py-2 ${met?.has(r.id) ? "bg-jade/15 ring-1 ring-jade/50" : "bg-black/20"}`}>
                    <p className="flex items-baseline gap-2">
                      <span className="font-black">{taiName(r.id, r.name)}</span>
                      {met?.has(r.id) && <span className="rounded-md bg-jade px-1.5 text-xs font-black text-ink">{t("符合")}</span>}
                    </p>
                    <p className="mt-0.5 text-sm text-ivory-dim">{text(r)}</p>
                    {without.length > 0 && (
                      <p className="mt-0.5 text-xs text-mist">
                        {t("不並計：{list}", { list: without.map((o) => taiName(o.id, o.name)).join(t("、")) })}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
