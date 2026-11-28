// The five public categories, in nav order. Hrefs are lowercase routes (/events ...).
// Use it for nav links, chips and category pages so labels and paths never drift.

export const CATEGORIES = [
  { id: "events", label: "Events", href: "/events" },
  { id: "activities", label: "Activities", href: "/activities" },
  { id: "fitness", label: "Fitness", href: "/fitness" },
  { id: "shows", label: "Shows", href: "/shows" },
  { id: "bites", label: "Bites", href: "/bites" },
];

export const categoryById = Object.fromEntries(CATEGORIES.map((category) => [category.id, category]));
