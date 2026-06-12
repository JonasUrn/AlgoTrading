import type { Signal } from "@/lib/types";
import { SignalRow } from "./SignalRow";
import styles from "./SignalsGrid.module.css";

export function SignalsGrid({ signals }: { signals: Signal[] }) {
  if (signals.length === 0) {
    return (
      <section className={styles.empty}>
        <p>No live signals yet. Hit “Refresh signals” to fetch the latest bars.</p>
      </section>
    );
  }

  const maxWeight = Math.max(...signals.map((s) => Math.abs(s.weight)), 0.0001);

  return (
    <section>
      <h2 className={styles.title}>Live signals</h2>
      <div className={styles.grid}>
        {signals.map((s, i) => (
          <SignalRow key={s.symbol} signal={s} maxWeight={maxWeight} index={i} />
        ))}
      </div>
    </section>
  );
}
