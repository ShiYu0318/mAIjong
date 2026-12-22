"use client";

import { ScrollText } from "lucide-react";
import { GameIcon } from "@/components/Game/GameIcon";
import { PageShell } from "@/components/Game/PageShell";
import { TaiTable } from "@/components/HUD/TaiTable";
import { useT } from "@/lib/i18n";

export default function TaiTablePage() {
  const t = useT();
  return (
    <PageShell icon={<GameIcon icon={ScrollText} tone="pink" size={60} />} backHref="/tutor/lesson/tai" backLabel={t("台數課程")}
      title={t("台數表")} subtitle={t("牌桌計分用的標準台數。打牌時按 B 也能打開。")}>
      <TaiTable />
    </PageShell>
  );
}
