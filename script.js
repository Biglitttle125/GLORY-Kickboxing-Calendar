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
  const sorted = [...events].sort((a, b) => a.date.localeCompare(b.date));
  const upcoming = sorted.filter((event) => safeDate(event.date) >= new Date(Date.UTC(
    today.getFullYear(), today.getMonth(), today.getDate()
  )));
  byId("event-count").textContent = String(sorted.length);
  byId("upcoming-count").textContent = String(upcoming.length);
  byId("past-count").textContent = String(sorted.length - upcoming.length);
  byId("schedule-count").textContent = `${upcoming.length} upcoming · ${sorted.length} total`;

  if (!sorted.length) {
    byId("event-list").innerHTML = '<div class="empty-state">No events have been added yet. The calendar is ready for verified GLORY event details.</div>';
    return;
  }

  byId("event-list").innerHTML = sorted.map((event) => {
    const date = safeDate(event.date);
    const month = new Intl.DateTimeFormat(undefined, {month:"short", timeZone:"UTC"}).format(date);
    const day = new Intl.DateTimeFormat(undefined, {day:"2-digit", timeZone:"UTC"}).format(date);
    const year = date.getUTCFullYear();
    const venue = [event.venue, event.city, event.country].filter(Boolean).join(" · ");
    const startInstant = eventStartInstant(event);
    const eventEndInstant = startInstant
      ? new Date(startInstant.getTime() + EVENT_DURATION_MS)
      : null;
    const isLive = startInstant !== null
      && now >= startInstant
      && now < eventEndInstant;
    const isEnded = eventEndInstant !== null && now >= eventEndInstant;
    const elapsedMs = isEnded
      ? now.getTime() - eventEndInstant.getTime()
      : 0;
    const elapsedMinutes = Math.floor(elapsedMs / 60000);
    const endedLabel = elapsedMs >= 72 * 60 * 60 * 1000
      ? (() => {
          const totalHours = Math.floor(elapsedMs / (60 * 60 * 1000));
          const days = Math.floor(totalHours / 24);
          const hours = totalHours % 24;
          return hours
            ? `ENDED ${days}D ${hours}H AGO`
            : `ENDED ${days}D AGO`;
        })()
      : elapsedMinutes < 60
        ? `ENDED ${elapsedMinutes} MINUTES AGO`
        : (() => {
            const hours = Math.floor(elapsedMinutes / 60);
            const minutes = elapsedMinutes % 60;
            return minutes
              ? `ENDED ${hours}H ${minutes}M AGO`
              : `ENDED ${hours} ${hours === 1 ? "HOUR" : "HOURS"} AGO`;
          })();
    const visitorLocalTime = startInstant
      ? new Intl.DateTimeFormat(undefined, { year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", timeZoneName: "short" }).format(startInstant)
      : "";
    const time = event.start
      ? `<span class="event-time-local" title="Your local time: ${escapeHtml(visitorLocalTime)}" aria-label="Venue time: ${escapeHtml(event.start)} ${escapeHtml(event.timezone || "")}; your local time: ${escapeHtml(visitorLocalTime)}">${escapeHtml(event.start)} ${event.timezone === "UTC" ? "GMT" : escapeHtml(event.timezone)} · confirmed by GLORY</span>`
      : "Start time to be confirmed · All-day calendar entry";
    const liveBadge = isLive
      ? '<span class="live-badge" role="status"><span class="live-dot" aria-hidden="true"></span>LIVE NOW</span>'
      : isEnded
        ? `<span class="ended-badge" role="status">${endedLabel}</span>`
        : "";
    const link = event.url
      ? `<a class="event-link" href="${escapeHtml(event.url)}" target="_blank" rel="noopener noreferrer">Event details ↗</a>`
      : "";
    const artwork = event.image
      ? `<div class="event-artwork"><img src="${escapeHtml(event.image)}" alt="${escapeHtml(event.name)} event artwork" loading="lazy"></div>`
      : '<div class="event-artwork event-artwork-placeholder" aria-hidden="true"><span>GLORY</span></div>';
    return `<article class="event-card${isLive ? " is-live" : isEnded ? " is-ended" : ""}">
      <div class="event-date"><span class="month">${escapeHtml(month)}</span><span class="day">${escapeHtml(day)}</span><span class="year">${year}</span></div>
      ${artwork}
      <div class="event-info"><h3>${escapeHtml(event.name)} ${liveBadge}</h3><p class="event-meta">${escapeHtml(venue || "Venue to be announced")}</p><p class="event-time">${time}</p></div>
      ${link}
    </article>`;
  }).join("");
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
