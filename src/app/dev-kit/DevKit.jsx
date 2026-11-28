"use client";

import { useState } from "react";
import SoftBanner from "@/components/SoftBanner";
import { useLocation, useLocationParams } from "@/components/LocationContext";
import { RequireAdmin, RequireAuth, RequireHost, useAuth } from "@/components/auth";
import { ListingCard, ListingCardSkeleton, SaveButton, variantForCategory } from "@/components/listing";
import {
  Button,
  Card,
  Chip,
  Dialog,
  Drawer,
  EmptyState,
  ErrorState,
  Input,
  Notice,
  Select,
  Sheet,
  Skeleton,
  SkeletonCard,
  SkeletonRow,
  Spinner,
  Textarea,
} from "@/components/ui";
import { ApiError, listings } from "@/lib/api";
import { useApi } from "@/lib/api/hooks";
import { formatDay, formatDistance, formatNpr, formatTime, formatWhen, sizeLabel } from "@/lib/format";
import styles from "./DevKit.module.css";

const SAMPLE = "2026-12-05T13:00:00Z";

export default function DevKit() {
  const { status, user, memberships, isAdmin, openLogin, signOut } = useAuth();
  const { location, openPicker, clearLocation } = useLocation();
  const params = useLocationParams();
  const [pressed, setPressed] = useState(["free"]);
  const [dialog, setDialog] = useState(null);
  const [loading, setLoading] = useState(false);
  const { data, error, loading: listLoading, reload } = useApi(
    (signal) => listings.list({ limit: 20, ...params }, { signal }),
    [params.lat, params.lng],
  );
  const items = data?.items ?? [];
  const offline = new ApiError(0, "network_error", "Can't reach ZOURE. Check your connection and try again.");

  function toggle(id) {
    setPressed((current) => (current.includes(id) ? current.filter((item) => item !== id) : [...current, id]));
  }

  return (
    <div className={styles.page}>
      <header className={styles.section}>
        <h1 style={{ margin: 0, fontSize: 44, letterSpacing: "-0.07em" }}>
          Dev kit <span className={styles.accent}>foundation</span>
        </h1>
        <SoftBanner />
        <div id="state" className={styles.mono}>
          {`auth: ${status}${user ? ` / ${user.name ?? user.phone ?? user.email} / role ${user.role} / memberships ${memberships.length} / admin ${isAdmin}` : ""}\nlocation: ${location ? JSON.stringify(location) : "none"}\nparams: ${JSON.stringify(params)}`}
        </div>
        <div className={styles.row}>
          <Button onClick={() => openLogin({ reason: "Sign in to try the modal." })}>Open login</Button>
          <Button variant="secondary" onClick={() => signOut()}>
            Sign out
          </Button>
          <Button variant="secondary" onClick={() => openPicker({ hint: "Choose where you are to filter by distance." })}>
            Open picker with hint
          </Button>
          <Button variant="quiet" onClick={clearLocation}>
            Clear location
          </Button>
        </div>
      </header>

      <section className={styles.section} aria-labelledby="k-buttons">
        <h2 id="k-buttons">Buttons, chips, spinner</h2>
        <div className={styles.row}>
          <Button>Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="quiet">Quiet</Button>
          <Button variant="danger">Danger</Button>
          <Button disabled>Disabled</Button>
          <Button loading={loading} onClick={() => { setLoading(true); setTimeout(() => setLoading(false), 1500); }}>
            {loading ? "Saving…" : "Click to load"}
          </Button>
          <Button size="sm" variant="secondary">Small</Button>
          <Button href="/events" variant="secondary">Link button</Button>
          <Spinner label="Loading" />
        </div>
        <div className={styles.row} role="group" aria-label="Filters">
          {["free", "today", "weekend"].map((id) => (
            <Chip key={id} selected={pressed.includes(id)} onClick={() => toggle(id)}>
              {id}
            </Chip>
          ))}
          <Chip count={12}>With count</Chip>
          <Chip href="/shows" selected>Link chip (current)</Chip>
        </div>
      </section>

      <section className={styles.section} aria-labelledby="k-states">
        <h2 id="k-states">Cards, notices, states</h2>
        <div className={styles.two}>
          <Card>Plain card. Quiet border, 4% fill, soft shadow.</Card>
          <Card interactive>Interactive card (hover lifts 2px).</Card>
        </div>
        <div className={styles.two}>
          <Notice>Info notice with an icon.</Notice>
          <Notice tone="success" title="Saved">Success notice with a title.</Notice>
          <Notice tone="warn" action={<Button size="sm" variant="secondary">Retry</Button>}>Warning with an action.</Notice>
          <Notice tone="error" title="Couldn't save">Error notice, announced at once.</Notice>
        </div>
        <div className={styles.two}>
          <EmptyState title="Nothing saved yet" text="Tap the heart on any listing and it will wait for you here." action={<Button href="/events">Find something to do</Button>} />
          <ErrorState error={offline} onRetry={() => {}} />
        </div>
        <div className={styles.two}>
          <SkeletonCard />
          <div style={{ display: "grid", gap: 12 }} aria-busy="true">
            <SkeletonRow />
            <SkeletonRow />
            <Skeleton width="60%" height={20} />
          </div>
        </div>
      </section>

      <section className={styles.section} aria-labelledby="k-fields">
        <h2 id="k-fields">Fields</h2>
        <div className={styles.two}>
          <Input label="Name" hint="As on your ID." placeholder="Sita Rai" />
          <Input label="Phone" prefix="+977" placeholder="98XXXXXXXX" error="Enter a Nepali mobile number like 98XXXXXXXX." />
          <Select label="District" defaultValue="Lalitpur">
            <option>Kathmandu</option>
            <option>Lalitpur</option>
            <option>Bhaktapur</option>
          </Select>
          <Textarea label="About" required />
        </div>
        <div className={styles.row}>
          <Button variant="secondary" onClick={() => setDialog("dialog")}>Open dialog</Button>
          <Button variant="secondary" onClick={() => setDialog("sheet")}>Open sheet</Button>
          <Button variant="secondary" onClick={() => setDialog("drawer")}>Open drawer</Button>
        </div>
        <Dialog open={dialog === "dialog"} onClose={() => setDialog(null)} title="Cancel this booking?" description="You will get a full refund." footer={<><Button variant="quiet" onClick={() => setDialog(null)}>Keep it</Button><Button variant="danger" onClick={() => setDialog(null)}>Cancel booking</Button></>}>
          <p style={{ margin: 0 }}>Dialog body. Tab stays inside; Escape closes.</p>
          <Input label="Reason (optional)" data-autofocus />
        </Dialog>
        <Sheet open={dialog === "sheet"} onClose={() => setDialog(null)} title="Sheet" description="Bottom sheet on phones.">
          <p style={{ margin: 0 }}>Sheet body.</p>
        </Sheet>
        <Drawer open={dialog === "drawer"} onClose={() => setDialog(null)} title="Filters" footer={<Button onClick={() => setDialog(null)}>Show results</Button>}>
          <div style={{ display: "grid", gap: 14 }}>
            <Chip selected>Free</Chip>
            <Input label="Max price" placeholder="Rs" />
          </div>
        </Drawer>
      </section>

      <section className={styles.section} aria-labelledby="k-format">
        <h2 id="k-format">Format helpers (Asia/Kathmandu)</h2>
        <pre className={styles.mono} id="format">{[
          `formatNpr(1200) = ${formatNpr(1200)}   formatNpr(1200000) = ${formatNpr(1200000)}`,
          `formatWhen(${SAMPLE}) = ${formatWhen(SAMPLE)}`,
          `formatDay / formatTime = ${formatDay(SAMPLE)} / ${formatTime(SAMPLE)}`,
          `formatDistance(1.2) = ${formatDistance(1.2)}   (0.35) = ${formatDistance(0.35)}   (null) = ${formatDistance(null)}`,
          `sizeLabel(10, 49, 300) = ${sizeLabel(10)}, ${sizeLabel(49)}, ${sizeLabel(300)}`,
        ].join("\n")}</pre>
      </section>

      <section className={styles.section} aria-labelledby="k-guards">
        <h2 id="k-guards">Guards</h2>
        <div className={styles.two}>
          <div id="guard-auth"><RequireAuth reason="Sign in to see your tickets."><Notice tone="success">RequireAuth: you are signed in.</Notice></RequireAuth></div>
          <div id="guard-host"><RequireHost><Notice tone="success">RequireHost: you are a host member.</Notice></RequireHost></div>
          <div id="guard-admin"><RequireAdmin><Notice tone="success">RequireAdmin: you are an admin.</Notice></RequireAdmin></div>
        </div>
      </section>

      <section className={styles.section} aria-labelledby="k-cards">
        <h2 id="k-cards">Listing cards {listLoading ? "(loading)" : `(${items.length}, scope ${data?.scope?.mode ?? "?"})`}</h2>
        <div className={styles.row}>
          <Button size="sm" variant="secondary" onClick={reload}>Reload</Button>
          <SaveButton listingId="l1" title="Lalitpur street food festival" />
        </div>
        {error && <ErrorState error={error} onRetry={reload} />}

        <h3>standard</h3>
        <div className={styles.grid} aria-busy={listLoading}>
          {listLoading && items.length === 0 ? Array.from({ length: 4 }, (_, i) => <ListingCardSkeleton key={i} />) : items.map((item, index) => <ListingCard key={item.id} listing={item} priority={index < 3} />)}
        </div>

        <h3>poster</h3>
        <div className={styles.posters}>
          {listLoading && items.length === 0 ? Array.from({ length: 3 }, (_, i) => <ListingCardSkeleton key={i} variant="poster" />) : items.slice(0, 6).map((item) => <ListingCard key={item.id} listing={item} variant="poster" />)}
        </div>

        <h3>place</h3>
        <div className={styles.grid}>
          {listLoading && items.length === 0 ? Array.from({ length: 3 }, (_, i) => <ListingCardSkeleton key={i} variant="place" />) : items.filter((item) => variantForCategory(item.category) === "place" || item.category === "activities").map((item) => <ListingCard key={item.id} listing={item} variant="place" />)}
        </div>

        <h3>row</h3>
        <div className={styles.list}>
          {listLoading && items.length === 0 ? Array.from({ length: 3 }, (_, i) => <ListingCardSkeleton key={i} variant="row" />) : items.map((item) => <ListingCard key={item.id} listing={item} variant="row" />)}
        </div>
      </section>
    </div>
  );
}
