const FEED_URL = "https://biglitttle125.github.io/GLORY-Kickboxing-Calendar/docs/calendar.ics";

const byId = (id) => document.getElementById(id);
const safeDate = (value) => {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(Date.UTC(year, month - 1, day));
};
const formatDate = (value) => new Intl.DateTimeFormat(undefined, {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
}).format(safeDate(value));
const escapeHtml = (value = "") => String(value).replace(/[&<>"']/g, (char) => ({
  "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
})[char]);

function renderEvents(events) {
  const today = new Date();
  today.setHours(0, 0, 0, 0);
  const sorted = [...events].sort((a, b) => a.date.localeCompare(b.date));
  const upcoming = sorted.filter((event) => safeDate(event.date) >= new Date(Date.UTC(
    today.getFullYear(), today.getMonth(), today.getDate()
  )));
  byId("event-count").textContent = String(sorted.length);
  byId("upcoming-count").textContent = String(upcoming.length);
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
    const time = event.start
      ? `${escapeHtml(event.start)} GMT · confirmed by GLORY`
      : "Start time to be confirmed · All-day calendar entry";
    const link = event.url
      ? `<a class="event-link" href="${escapeHtml(event.url)}" target="_blank" rel="noopener noreferrer">Event details ↗</a>`
      : "";
    const artwork = event.image
      ? `<div class="event-artwork"><img src="${escapeHtml(event.image)}" alt="${escapeHtml(event.name)} event artwork" loading="lazy"></div>`
      : `<div class="event-artwork event-artwork-placeholder" aria-hidden="true"><span>GLORY</span></div>`;
    return `<article class="event-card">
      <div class="event-date"><span class="month">${escapeHtml(month)}</span><span class="day">${escapeHtml(day)}</span><span class="year">${year}</span></div>
      ${artwork}
      <div class="event-info"><h3>${escapeHtml(event.name)}</h3><p class="event-meta">${escapeHtml(venue || "Venue to be announced")}</p><p class="event-time">${time}</p></div>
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
    byId("last-generated").textContent = payload.generated_at
      ? new Date(payload.generated_at).toLocaleString()
      : "On next build";
  } catch (error) {
    byId("event-list").innerHTML = `<div class="empty-state">Could not load the event schedule. Please try again later.</div>`;
    byId("schedule-count").textContent = "Unavailable";
    byId("event-count").textContent = "—";
    byId("upcoming-count").textContent = "—";
    byId("last-generated").textContent = "—";
    console.error(error);
  }
}
init();
