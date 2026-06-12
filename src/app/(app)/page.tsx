"use client";

import { useCallback, useEffect, useState } from "react";

import { SignalsGrid } from "@/components/SignalsGrid";
import { WinrateCard } from "@/components/WinrateCard";
import { api } from "@/lib/api";
import type { StrategyDetail, StrategySummary } from "@/lib/types";
import styles from "./dashboard.module.css";

const STRATEGY_KEY = "tsmom_voltarget";

export default function Dashboard() {
  const [detail, setDetail] = useState<StrategyDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [refreshing, setRefreshing] = useState(false);

  const load = useCallback(async () => {
    try {
      const list = await api.get<StrategySummary[]>("/strategies");
      const key = list.find((s) => s.key === STRATEGY_KEY)?.key ?? list[0]?.key;
      if (!key) {
        setError("No strategies registered.");
        return;
      }
      const d = await api.get<StrategyDetail>(`/strategies/${key}`);
      setDetail(d);
      setError(null);
    } catch {
      setError("Could not load strategy data.");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const refresh = async () => {
    if (!detail) return;
    setRefreshing(true);
    try {
      await api.post(`/strategies/${detail.key}/refresh`);
      await load();
    } finally {
      setRefreshing(false);
    }
  };

  if (error) return <main className={styles.page}><p className={styles.error}>{error}</p></main>;
  if (!detail) return <main className={styles.page}><p className={styles.loading}>Loading…</p></main>;

  return (
    <main className={styles.page}>
      <div className={styles.header}>
        <div>
          <h1 className={styles.heading}>{detail.name}</h1>
          <p className={styles.desc}>{detail.description}</p>
        </div>
        <button className={styles.refresh} onClick={refresh} disabled={refreshing}>
          {refreshing ? "Refreshing…" : "Refresh signals"}
        </button>
      </div>

      <WinrateCard
        winRate={detail.win_rate}
        openCount={detail.open_count}
        closedCount={detail.closed_count}
        barInterval={detail.bar_interval}
      />

      <SignalsGrid signals={detail.open_signals} />
    </main>
  );
}
