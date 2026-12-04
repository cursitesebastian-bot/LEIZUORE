"use client";

import { useEffect, useRef } from "react";

export function videoOf(item) {
  return item?.video_url || item?.highlights?.video_url || "";
}

// Silent looping preview that sits on top of the poster image. With reduced motion it stays paused on the poster.
export default function PosterVideo({ src, poster }) {
  const ref = useRef(null);
  useEffect(() => {
    const video = ref.current;
    if (video && window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      video.pause();
    }
  }, [src]);
  if (!src) return null;
  return (
    <video
      ref={ref}
      src={src}
      poster={poster || undefined}
      autoPlay
      muted
      loop
      playsInline
      preload="metadata"
      aria-hidden="true"
      tabIndex={-1}
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        objectFit: "cover",
        borderRadius: "inherit",
        pointerEvents: "none",
      }}
    />
  );
}
