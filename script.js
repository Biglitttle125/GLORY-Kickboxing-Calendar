const FEED_URL = "https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/docs/glory-kickboxing.ics";
const EVENT_DURATION_MS = 3 * 60 * 60 * 1000;

const byId = (id) => document.getElementById(id);
const safeDate = (value) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day));
};
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[char]);

// Convert a wall-clock event time in its IANA timezone into an absolute instant.
function eventStartInstant(event) {
  if (!event.start || !event.timezone) return null;
  const [year, month, day] = event.date.split("-").map(Number);
  const [hour, minute] = event.start.split(":").map(Number);
  const desired = Date.UTC(year, month - 1, day, hour, minute);
  let guess = desired;

  try {
    const formatter = new Intl.DateTimeFormat("en-GB", {
      timeZone: event.timezone,
      year: "numeric", month: "2-digit", day: "2-digit",
      hour: "2-digit", minute: "2-digit", second: "2-digit",
      hourCycle: "h23"
    });

    for (let i = 0; i < 3; i += 1) {
      const parts = Object.fromEntries(formatter.formatToParts(new Date(guess))
        .filter((part) => part.type !== "literal")
        .map((part) => [part.type, Number(part.value)]));
      const represented = Date.UTC(
        parts.year, parts.month - 1, parts.day,
        parts.hour, parts.minute, parts.second
      );
      const difference = desired - represented;
      guess += difference;
      if (difference === 0) break;
    }
    return new Date(guess);
  } catch {
    return null;
  }
}

function renderEvents(events) {
  const now = new Date();
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
  const todayUtc = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()));
  // Keep the complete event list in reverse chronological order, newest first.
  const sorted = [...events].sort((a, b) =>
    b.date.localeCompare(a.date) || a.id.localeCompare(b.id)
  );
  const upcoming = sorted.filter((event) => safeDate(event.date) >= todayUtc);
  // "Latest event" means the next event on the calendar: the earliest upcoming date.
  const latestEvent = upcoming.length ? upcoming[upcoming.length - 1] : null;
  const upcomingEvents = upcoming.filter((event) => event !== latestEvent);
  const previousEvents = sorted.filter((event) => safeDate(event.date) < todayUtc);
  byId("event-count").textContent = String(sorted.length);
  byId("upcoming-count").textContent = String(upcoming.length);
  byId("past-count").textContent = String(sorted.length - upcoming.length);
  byId("schedule-count").textContent = `${upcoming.length} upcoming · ${sorted.length} total`;

  if (!sorted.length) {
    byId("event-list").innerHTML = '<div class="empty-state">No events have been added yet. The calendar is ready for verified GLORY event details.</div>';
    return;
  }

  const renderGroup = (title, groupEvents, isLatest = false, isUpcoming = false) => {
    if (!groupEvents.length) return "";
    const heading = `<div class="event-group-heading${isLatest ? " latest-group-heading" : ""}"><h3>${title}</h3><span>${groupEvents.length} ${groupEvents.length === 1 ? "event" : "events"}</span></div>`;
    const cards = groupEvents.map((event) => {
    const date = safeDate(event.date);
    const month = new Intl.DateTimeFormat(undefined, {month:"short", timeZone:"UTC"}).format(date);
    const day = new Intl.DateTimeFormat(undefined, {day:"2-digit", timeZone:"UTC"}).format(date);
    const year = date.getUTCFullYear();
    const venue = [event.venue, event.city, event.country].filter(Boolean).join(" · ");
    const startInstant = eventStartInstant(event);
    const eventEndInstant = startInstant
      ? new Date(startInstant.getTime() + EVENT_DURATION_MS)
      : null;
    const isPastDate = safeDate(event.date) < todayUtc;
    const isLive = !isPastDate
      && startInstant !== null
      && now >= startInstant
      && now < eventEndInstant;
    const isEnded = isPastDate;
    const visitorLocalTime = startInstant
      ? new Intl.DateTimeFormat(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }).format(startInstant)
      : "";
    const time = event.start
      ? `<span class="event-time-local" title="Your local time: ${escapeHtml(visitorLocalTime)}" aria-label="Venue time: ${escapeHtml(event.start)} ${escapeHtml(event.timezone || "")}; your local time: ${escapeHtml(visitorLocalTime)}">${escapeHtml(event.start)} ${event.timezone === "UTC" ? "GMT" : escapeHtml(event.timezone)} · confirmed by GLORY</span>`
      : "Start time to be confirmed · All-day calendar entry";
    const venueMeta = isPastDate
      ? ""
      : `<p class="event-meta">${escapeHtml(venue || "Venue to be announced")}</p>`;
    const timeMeta = isPastDate ? "" : `<p class="event-time">${time}</p>`;
    const liveBadge = isEnded
      ? '<span class="ended-badge" role="status">ENDED</span>'
      : isLive
        ? '<span class="live-badge" role="status"><span class="live-dot" aria-hidden="true"></span>LIVE NOW</span>'
        : "";
    const destination = event.fight_card_url || event.url;
    const link = destination
      ? `<a class="event-link" href="${escapeHtml(destination)}" target="_blank" rel="noopener noreferrer">Event Details ↗</a>`
      : "";
    const artwork = event.image
      ? `<div class="event-artwork"><img src="${escapeHtml(event.image)}" alt="${escapeHtml(event.name)} event artwork" loading="lazy"></div>`
      : '<div class="event-artwork event-artwork-placeholder" aria-hidden="true"><span>GLORY</span></div>';
    const mainFight = Array.isArray(event.fight_card) && event.fight_card.length ? event.fight_card[0] : null;
    const normalizeFightText = (value) => String(value || "")
      .toLowerCase()
      .replace(/\\bvs\\.?\\b/g, "")
      .replace(/[^a-z0-9]/g, "");
    const eventNameKey = normalizeFightText(event.name);
    const matchupKey = mainFight
      ? normalizeFightText(`${mainFight.fighter1} ${mainFight.fighter2}`)
      : "";
    const alreadyShowsMainFight = eventNameKey === matchupKey;
    const mainFightNames = mainFight && !alreadyShowsMainFight
      ? `<p class="event-fighters">${escapeHtml(mainFight.fighter1)} vs. ${escapeHtml(mainFight.fighter2)}</p>`
      : "";
    const latestBadge = isLatest && !isLive ? '<span class="latest-badge">LATEST</span>' : "";
    const upcomingBadge = isUpcoming && !isLive ? '<span class="upcoming-badge">UPCOMING</span>' : "";
    return `<article class="event-card${isLatest ? " is-latest" : ""}${isLive ? " is-live" : isEnded ? " is-ended" : ""}">
      <div class="event-date"><span class="month">${escapeHtml(month)}</span><span class="day">${escapeHtml(day)}</span><span class="year">${year}</span></div>
      ${artwork}
      <div class="event-info"><h3>${escapeHtml(event.name)} ${latestBadge} ${upcomingBadge} ${liveBadge}</h3>${mainFightNames}${venueMeta}${timeMeta}</div>
      ${link}
    </article>`;
    }).join("");
    return heading + cards;
  };

  byId("event-list").innerHTML =
    renderGroup("Upcoming events", upcomingEvents, false, true) +
    renderGroup("Latest event", latestEvent ? [latestEvent] : [], true) +
    renderGroup("Previous events", previousEvents);
}

async function init() {
  byId("feed-url").textContent = FEED_URL;
  byId("copy-url").addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(FEED_URL);
      byId("copy-status").textContent = "Calendar URL copied.";
    } catch {
      byId("copy-status").textContent = "Copy unavailable in this browser. Select the URL above to copy it.";
    }
  });

  try {
    const response = await fetch("docs/events.json", {cache:"no-store"});
    if (!response.ok) throw new Error(`Event data returned HTTP ${response.status}`);
    const payload = await response.json();
    if (!Array.isArray(payload.events)) throw new Error("The event data format is invalid.");
    renderEvents(payload.events);
    // Recheck periodically so an already-open page switches to LIVE automatically.
    window.setInterval(() => renderEvents(payload.events), 30 * 1000);
    byId("last-generated").textContent = payload.generated_at
      ? new Date(payload.generated_at).toLocaleDateString()
      : "On next build";
  } catch (error) {
    byId("event-list").innerHTML = '<div class="empty-state">Could not load the event schedule. Please try again later.</div>';
    byId("schedule-count").textContent = "Unavailable";
    byId("event-count").textContent = "—";
    byId("upcoming-count").textContent = "—";
    byId("past-count").textContent = "—";
    byId("last-generated").textContent = "—";
    console.error(error);
  }
}
init();
