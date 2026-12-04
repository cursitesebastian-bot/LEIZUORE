import styles from "./WaveLoader.module.css";

export default function WaveLoader() {
  return (
    <div className={styles.loader} role="status" aria-live="polite">
      <div className={styles.waves} aria-hidden="true">
        <span className={styles.wave} />
        <span className={`${styles.wave} ${styles.second}`} />
        <span className={`${styles.wave} ${styles.third}`} />
      </div>
      <p>Loading</p>
    </div>
  );
}
