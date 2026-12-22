"use client";

import { Panel } from "@/components/Game/Panel";
import type { PlayerStats } from "@/lib/api";
import { taiName, useT } from "@/lib/i18n";

const percent = (v: number | null) => (v === null ? "—" : `${(v * 100).toFixed(1)}%`);

/** Horizontal bars of one measure, each row carrying its own number. */
function Bars({ rows, wide = false }: { rows: { key: string; label: string; count: number; note?: string }[]; wide?: boolean }) {
  const top = Math.max(1, ...rows.map((r) => r.count));
  return (
    <ul className="space-y-2.5">
      {rows.map((r) => (
        <li key={r.key} className={`grid ${wide ? "grid-cols-[9.5rem_1fr_auto]" : "grid-cols-[5rem_1fr_auto]"} items-center gap-3`}>
          <span className="truncate font-bold" title={r.label}>{r.label}</span>
          <span className="h-3 rounded-full bg-black/25" aria-hidden="true">
            {r.count > 0 && (
              <span className="block h-full min-w-1 rounded-r rounded-l-full bg-gold" style={{ width: `${(r.count / top) * 100}%` }} />
            )}
          </span>
          <span className="tabular min-w-12 text-right text-ivory-dim">{r.note ?? r.count}</span>
        </li>
      ))}
    </ul>
  );
}

export function Stats({ stats }: { stats: PlayerStats }) {
  const t = useT();
  const tiles: [string, string, string][] = [
    [t("胡牌率"), percent(stats.win_rate), t("{n} / {of} 手", { n: stats.wins, of: stats.hands })],
    [t("自摸占胡牌"), percent(stats.self_draw_share), t("{n} / {of} 手", { n: stats.self_draws, of: stats.wins })],
    [t("放槍率"), percent(stats.deal_in_rate), t("{n} / {of} 手", { n: stats.deal_ins, of: stats.hands })],
    [t("胡牌平均台數"), stats.avg_tai === null ? "—" : stats.avg_tai.toFixed(1), t("含莊家台")],
  ];
  return (
    <>
      <section aria-label={t("戰績")} className="mt-5 grid grid-cols-2 gap-4 lg:grid-cols-4">
        {tiles.map(([label, value, note]) => (
          <Panel key={label} className="text-center max-sm:!p-4">
            <p className="text-sm text-mist">{label}</p>
            <p className="mt-1 font-display text-3xl font-black sm:text-4xl">{value}</p>
            <p className="tabular mt-1 text-xs text-mist">{note}</p>
          </Panel>
        ))}
      </section>
      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Panel title={t("名次分布")} action={stats.avg_placement !== null && (
          <span className="tabular text-sm text-mist">{t("{n} 場，平均第 {avg} 名", { n: stats.matches, avg: stats.avg_placement.toFixed(2) })}</span>
        )}>
          {stats.matches === 0 ? <p className="text-mist">{t("打完一整場就會有名次。")}</p> : (
            <Bars rows={stats.placements.map((count, i) => ({ key: String(i), label: t("第 {n} 名", { n: i + 1 }), count,
              note: `${count} · ${Math.round((count / stats.matches) * 100)}%` }))} />
          )}
        </Panel>
        <Panel title={t("最常胡的台型")}>
          {stats.tai_types.length === 0 ? <p className="text-mist">{t("胡牌之後，這裡會列出你最常拿到的台。")}</p> : (
            <Bars wide rows={stats.tai_types.map((x) => ({ key: x.id, label: taiName(x.id, x.name), count: x.count,
              note: t("{n} 次", { n: x.count }) }))} />
          )}
        </Panel>
      </div>
    </>
  );
}
