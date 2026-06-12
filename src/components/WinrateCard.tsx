import styles from "./WinrateCard.module.css";

interface Props {
  winRate: number;
  openCount: number;
  closedCount: number;
  barInterval: string;
}

export function WinrateCard({ winRate, openCount, closedCount, barInterval }: Props) {
  const pct = (winRate * 100).toFixed(1);
  const hasData = closedCount > 0;

  return (
    <section className={`${styles.card} rise`}>
      <div className={styles.primary}>
        <span className={styles.label}>Win rate</span>
        <div className={styles.value}>
          {hasData ? (
            <>
              <span className="mono">{pct}</span>
              <span className={styles.unit}>%</span>
            </>
          ) : (
            <span className={styles.empty}>—</span>
          )}
        </div>
        {!hasData && (
          <p className={styles.note}>No resolved trades yet — tracking forward.</p>
        )}
      </div>

      <div className={styles.stats}>
        <Stat label="Open positions" value={openCount} />
        <Stat label="Closed trades" value={closedCount} />
        <Stat label="Bar interval" value={barInterval} mono={false} />
      </div>
    </section>
  );
}

function Stat({ label, value, mono = true }: { label: string; value: number | string; mono?: boolean }) {
  return (
    <div className={styles.stat}>
      <span className={styles.statLabel}>{label}</span>
      <span className={`${styles.statValue} ${mono ? "mono" : ""}`}>{value}</span>
    </div>
  );
}
