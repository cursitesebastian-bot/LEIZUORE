import Link from "next/link";
import styles from "./HostYourEvent.module.css";

const iconProps = {
  width: 22,
  height: 22,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 1.8,
  strokeLinecap: "round",
  strokeLinejoin: "round",
  "aria-hidden": "true",
  focusable: "false",
};

const benefits = [
  {
    text: "Get discovered by people nearby",
    icon: (
      <svg {...iconProps}>
        <path d="M12 21s7-5.6 7-11a7 7 0 1 0-14 0c0 5.4 7 11 7 11z" />
        <circle cx="12" cy="10" r="2.5" />
      </svg>
    ),
  },
  {
    text: "Sell tickets and take bookings",
    icon: (
      <svg {...iconProps}>
        <path d="M3 9a2 2 0 0 0 0 6v3a1 1 0 0 0 1 1h16a1 1 0 0 0 1-1v-3a2 2 0 0 1 0-6V6a1 1 0 0 0-1-1H4a1 1 0 0 0-1 1z" />
        <path d="M14 5v14" strokeDasharray="2 3" />
      </svg>
    ),
  },
  {
    text: "See who's coming and check them in with QR",
    icon: (
      <svg {...iconProps}>
        <rect x="3" y="3" width="7" height="7" rx="1" />
        <rect x="14" y="3" width="7" height="7" rx="1" />
        <rect x="3" y="14" width="7" height="7" rx="1" />
        <path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M20 20h-3v-3" />
      </svg>
    ),
  },
];

const steps = [
  {
    number: "01",
    title: "Create your event",
    text: "Add the details, date, location and ticket or booking options.",
  },
  {
    number: "02",
    title: "Publish after a quick review",
    text: "Our team reviews every event before it goes live.",
  },
  {
    number: "03",
    title: "Welcome your guests",
    text: "See bookings and check guests in with a QR scanner.",
  },
];

const bars = [
  { day: "Mon", value: 30 },
  { day: "Tue", value: 45 },
  { day: "Wed", value: 38 },
  { day: "Thu", value: 62 },
  { day: "Fri", value: 55 },
  { day: "Sat", value: 100, highlight: true },
  { day: "Sun", value: 72 },
];

const attendees = [
  { name: "Aarav S.", status: "Checked in" },
  { name: "Maya T.", status: "Booked" },
  { name: "Prakash G.", status: "Booked" },
  { name: "Sita R.", status: "Booked" },
];

export default function HostYourEvent() {
  return (
    <section className={styles.section} aria-labelledby="host-your-event-title">
      <div className={styles.inner}>
        <div className={styles.hero}>
          <div className={styles.copy}>
            <p className={styles.eyebrow}>For organizers</p>
            <h2 id="host-your-event-title">Host your event</h2>
            <p className={styles.subheading}>
              List your run club, show, restaurant night or workshop and reach
              people near you.
            </p>
            <ul className={styles.benefits}>
              {benefits.map((benefit) => (
                <li key={benefit.text}>
                  <span className={styles.icon}>{benefit.icon}</span>
                  <span>{benefit.text}</span>
                </li>
              ))}
            </ul>
            <div className={styles.actions}>
              <Link className={styles.primary} href="/host" target="_blank" rel="noopener">
                Start hosting
              </Link>
              <a className={styles.secondary} href="#host-how-it-works">
                See how it works
              </a>
            </div>
          </div>

          <div className={styles.dashboard}>
            <div className={styles.dashHeader}>
              <div>
                <p className={styles.dashLabel}>Your event</p>
                <h3>Saturday sunrise run, Jawalakhel</h3>
              </div>
              <span className={styles.sample}>Sample data</span>
            </div>

            <div className={styles.stats}>
              <div>
                <p className={styles.statValue}>48</p>
                <p className={styles.statLabel}>Bookings</p>
              </div>
              <div>
                <p className={styles.statValue}>32</p>
                <p className={styles.statLabel}>Checked in</p>
              </div>
            </div>

            <div className={styles.chart}>
              <p className={styles.dashLabel}>Bookings this week</p>
              <div className={styles.bars} aria-hidden="true">
                {bars.map((bar) => (
                  <div className={styles.barCol} key={bar.day}>
                    <div
                      className={`${styles.bar} ${
                        bar.highlight ? styles.barHighlight : ""
                      }`}
                      style={{ "--value": bar.value }}
                    />
                    <span>{bar.day}</span>
                  </div>
                ))}
              </div>
              <p className={styles.srOnly}>
                Sample chart: bookings rise through the week and peak on
                Saturday.
              </p>
            </div>

            <div>
              <p className={styles.dashLabel}>Upcoming attendees</p>
              <ul className={styles.attendees}>
                {attendees.map((person) => (
                  <li key={person.name}>
                    <span className={styles.avatar} aria-hidden="true">
                      {person.name.charAt(0)}
                    </span>
                    <span className={styles.name}>{person.name}</span>
                    <span
                      className={`${styles.status} ${
                        person.status === "Checked in" ? styles.statusDone : ""
                      }`}
                    >
                      {person.status}
                    </span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </div>

        <section
          className={styles.how}
          id="host-how-it-works"
          aria-labelledby="host-how-title"
        >
          <h3 id="host-how-title" className={styles.howTitle}>
            How hosting works
          </h3>
          <ol className={styles.steps}>
            {steps.map((step) => (
              <li key={step.number}>
                <span className={styles.stepNumber}>{step.number}</span>
                <div>
                  <h4>{step.title}</h4>
                  <p>{step.text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </div>
    </section>
  );
}
