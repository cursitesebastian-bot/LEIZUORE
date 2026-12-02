"use client";

import { Button } from "@/components/ui";
import { PinIcon } from "@/components/ui/icons";
import { useHydrated } from "@/lib/useHydrated";
import { useLocation } from "./LocationContext";
import styles from "./SoftBanner.module.css";

export default function SoftBanner({ className }) {
  const { location, openPicker } = useLocation();
  const hydrated = useHydrated();
  if (!hydrated || location) return null;

  return (
    <div className={`${styles.banner} ${className ?? ""}`} role="note">
      <PinIcon size={18} className={styles.icon} />
      <p className={styles.text}>Showing everything. Choose your location to see what&apos;s near you.</p>
      <Button variant="secondary" size="sm" onClick={openPicker}>
        Choose location
      </Button>
    </div>
  );
}

export { SoftBanner };
