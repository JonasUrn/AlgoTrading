import type { Signal } from "@/lib/types";
import styles from "./SignalRow.module.css";

interface Props {
  signal: Signal;
  maxWeight: number;
  index: number;
}

export function SignalRow({ signal, maxWeight, index }: Props) {
  const isLong = signal.direction > 0;
  const isFlat = signal.direction === 0;
  const widthPct = (Math.abs(signal.weight) / maxWeight) * 100;

  return (
    <article
      className={`${styles.card} rise`}
      style={{ animationDelay: `${Math.min(index * 0.04, 0.4)}s` }}
    >
      <div className={styles.top}>
        <span className={styles.symbol}>{signal.symbol}</span>
        <span className={isFlat ? styles.pillFlat : isLong ? styles.pillLong : styles.pillShort}>
          {isFlat ? "FLAT" : isLong ? "LONG" : "SHORT"}
        </span>
      </div>

      <div className={styles.weightTrack}>
        <div
          className={isLong ? styles.weightBarLong : styles.weightBarShort}
          style={{ width: `${widthPct}%` }}
        />
      </div>

      <div className={styles.meta}>
        <Meta label="Weight" value={(signal.weight * 100).toFixed(2) + "%"} />
        <Meta label="Price" value={formatPrice(signal.price)} />
        <Meta label="σ̂" value={(signal.sigma_hat * 100).toFixed(1) + "%"} />
      </div>

      <time className={styles.barTime}>{formatTime(signal.bar_time)}</time>
    </article>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div className={styles.metaItem}>
      <span className={styles.metaLabel}>{label}</span>
      <span className={`${styles.metaValue} mono`}>{value}</span>
    </div>
  );
}

function formatPrice(p: number): string {
  if (p >= 1000) return p.toLocaleString("en-US", { maximumFractionDigits: 0 });
  if (p >= 1) return p.toFixed(2);
  return p.toFixed(4);
}

function formatTime(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
