"use strict";
const $ = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});
const state = {
  sequence: -1,
  opportunities: [],
  source: null,
  quote_count: 0,
  selected: undefined,
  connected: false,
  received: 0,
  view: "opportunities",
};
let socket;
let reconnectTimer;
let reconnectDelay = 1000;
let generation = 0;
let historyBefore = null;
let archiveRequest = 0;
let archive = null;

function node(tag, text, className) {
  const element = document.createElement(tag);
  if (text !== undefined) element.textContent = text;
  if (className) element.className = className;
  return element;
}
function eventName(item) {
  return item.event_name || item.market.event_id.replaceAll("-vs-", " vs ").replaceAll("_", " ");
}
function bookName(item, id) { return item.sportsbook_names?.[id] || id; }
function signed(value) {
  const amount = Number(value);
  if (!Number.isFinite(amount))
    return String(value).startsWith("-") ? String(value) : "+" + String(value);
  return (amount >= 0 ? "+" : "") + number.format(amount);
}
function clock(value) {
  if (value && state.source?.mode === "historical") return new Date(value).toISOString().slice(11, 19) + " UTC";
  return value
    ? new Date(value).toLocaleTimeString([], {
        hour: "2-digit",
        minute: "2-digit",
        second: "2-digit",
        hour12: false,
      })
    : "—";
}
function logicalNow() {
  return state.source?.logical_time
    ? Date.parse(state.source.logical_time) + (state.source.clock_running === false ? 0 : Date.now() - state.received)
    : Date.now();
}
function age(item) {
  return Math.max(
    0,
    ...item.legs.map(
      (leg) => (logicalNow() - Date.parse(leg.quoted_at)) / 1000,
    ),
  );
}
function currentItems() {
  return state.opportunities.filter(
    (item) => age(item) <= (state.source?.max_age_seconds ?? 60) && (!item.event_start || logicalNow() < Date.parse(item.event_start)),
  );
}

function setConnection(label, kind) {
  if ($("connection").textContent !== label)
    $("connection").textContent = label;
  $("connection-dot").className = "dot " + kind;
}
function updateStatus() {
  if (!state.source) return;
  if (state.source.mode === "historical") {
    setConnection(state.connected ? "Historical archive" : "Archive unavailable", state.connected ? "historical" : "unavailable");
    $("freshness").textContent = "Replay clock paused";
    return;
  }
  const seconds =
    (state.source.age_seconds ?? 0) + (Date.now() - state.received) / 1000;
  const stale =
    state.source.freshness === "stale" ||
    seconds > state.source.max_age_seconds;
  if (!state.connected)
    setConnection(
      stale ? "Reconnecting · stale" : "Reconnecting",
      "reconnecting",
    );
  else if (state.source.freshness === "waiting")
    setConnection(state.source.configured === false ? "API key required" : "Waiting for odds", "reconnecting");
  else if (stale) setConnection("Quotes stale", "stale");
  else setConnection("Connected", "connected");
  $("freshness").textContent =
    state.source.age_seconds === null
      ? "Waiting"
      : Math.floor(seconds) + "s since snapshot";
  document.querySelectorAll("[data-age]").forEach((element) => {
    const item = state.opportunities.find(
      (entry) => entry.id === element.dataset.age,
    );
    if (item) element.textContent = Math.floor(age(item)) + "s";
  });
}

function detail(item) {
  const panel = node("div", undefined, "stake-panel");
  panel.append(
    node("h2", "Paper stake preview"),
    node(
      "p",
      number.format(Number(item.preview_budget)) + " unit cost budget",
      "preview-label",
    ),
  );
  panel.append(node("h3", eventName(item), "detail-event"));
  panel.append(
    node(
      "p",
      item.legs.length + "-way · " + item.market.period.replaceAll("_", " "),
      "detail-meta",
    ),
  );
  const preview = item.preview;
  item.legs.forEach((leg, index) => {
    const section = node("section", undefined, "quote-leg");
    const heading = node("div", undefined, "leg-heading");
    heading.append(
      node(
        "span",
        leg.outcome_id[0].toUpperCase() + leg.outcome_id.slice(1),
        "outcome-name",
      ),
      node(
        "span",
        Number.isFinite(Number(leg.decimal_odds))
          ? number.format(Number(leg.decimal_odds))
          : leg.decimal_odds,
        "leg-price",
      ),
    );
    const stake = node("div", undefined, "leg-stake");
    stake.append(
      node("span", "Paper stake"),
      node(
        "strong",
        preview.stakes.length
          ? number.format(Number(preview.stakes[index])) + " u"
          : "—",
      ),
    );
    section.append(
      heading,
      node(
        "p",
        bookName(item, leg.sportsbook_id) + " · quoted " + clock(leg.quoted_at),
        "leg-book",
      ),
      stake,
    );
    panel.append(section);
  });
  if (preview.stakes.length) {
    const totals = node("dl", undefined, "preview-totals");
    for (const [label, value, net] of [
      ["Total cost", number.format(Number(preview.total_cost)) + " u", false],
      ["Worst-case net profit", signed(preview.worst_profit) + " u", true],
    ]) {
      const polarity =
        Number(preview.worst_profit) > 0
          ? "positive"
          : Number(preview.worst_profit) < 0
            ? "negative"
            : "zero";
      const row = node("div", undefined, net ? "net " + polarity : "");
      row.append(node("dt", label), node("dd", value));
      totals.append(row);
    }
    panel.append(totals);
  }
  panel.append(
    node(
      "p",
      preview.status === "actionable"
        ? "Positive modeled profit in every outcome. Stake previews use quoted prices and the listed fee assumptions."
        : preview.reason,
      "preview-status",
    ),
  );
  const assumptions = node("details");
  assumptions.append(node("summary", "Limits, fees and settlement"));
  const list = node("ul");
  list.append(
    node(
      "li",
      "Settlement · " + item.market.settlement_rules.replaceAll("_", " "),
    ),
  );
  for (const note of preview.assumptions)
    list.append(node("li", note.replaceAll("_", " ")));
  assumptions.append(list);
  panel.append(assumptions);
  return panel;
}

function render() {
  const focusId = document.activeElement?.dataset.inspect;
  const assumptionsOpen = !!document.querySelector(
    ".stake-panel details[open]",
  );
  const items = currentItems();
  const query = $("search").value.trim().toLowerCase();
  const shape = $("market-filter").value;
  const minimum = Number($("min-return").value) || 0;
  const filtered = items.filter(
    (item) =>
      (shape === "all" || item.legs.length === Number(shape)) &&
      Number(item.theoretical_return) * 100 >= minimum &&
      (!query ||
        (
          eventName(item) +
          " " +
          item.legs.map((leg) => bookName(item, leg.sportsbook_id)).join(" ")
        )
          .toLowerCase()
          .includes(query)),
  );
  if (state.selected === undefined && filtered.length)
    state.selected = filtered[0].id;
  else if (
    state.selected != null &&
    !filtered.some((item) => item.id === state.selected)
  ) {
    state.selected = filtered[0]?.id;
  }
  $("clear-filters").hidden = !query && shape === "all" && minimum === 0;
  const desktop = matchMedia("(min-width:1120px)").matches;
  const tbody = $("market-rows");
  tbody.replaceChildren();
  for (const item of filtered) {
    const selected = state.selected === item.id;
    const row = node("tr", undefined, selected ? "selected" : "");
    const market = node("td");
    market.append(
      node("span", eventName(item), "event-name"),
      node(
        "span",
        item.legs.length +
          "-way moneyline · " +
          item.market.period.replaceAll("_", " "),
        "market-meta",
      ),
    );
    const books = node(
      "td",
      item.legs.map((leg) => bookName(item, leg.sportsbook_id)).join(" / "),
      "books-column books-list",
    );
    const returns = node("td", undefined, "numeric");
    returns.append(
      node(
        "span",
        signed(item.return_percent ?? Number(item.theoretical_return) * 100) +
          "%",
        "return-value",
      ),
    );
    const freshness = node("td", undefined, "age-column numeric");
    const ageValue = node("span", Math.floor(age(item)) + "s", "age-value");
    ageValue.dataset.age = item.id;
    freshness.append(ageValue);
    const action = node("td");
    const button = node("button", selected ? "Close" : "Stakes", "inspect");
    button.dataset.inspect = item.id;
    button.setAttribute(
      "aria-label",
      (selected ? "Close stakes for " : "Inspect stakes for ") +
        eventName(item),
    );
    button.setAttribute("aria-expanded", String(selected));
    button.setAttribute(
      "aria-controls",
      desktop ? "stake-panel" : "detail-" + item.id,
    );
    button.onclick = () => {
      state.selected = selected ? null : item.id;
      render();
    };
    action.append(button);
    row.append(market, books, returns, freshness, action);
    tbody.append(row);
    if (selected && !desktop) {
      const expansion = node("tr", undefined, "inline-detail");
      const cell = node("td");
      cell.colSpan = 5;
      const panel = detail(item);
      panel.id = "detail-" + item.id;
      cell.append(panel);
      expansion.append(cell);
      tbody.append(expansion);
    }
  }
  const selectedItem = filtered.find((item) => item.id === state.selected);
  const aside = $("stake-panel");
  aside.replaceChildren();
  if (desktop && selectedItem) {
    const panel = detail(selectedItem);
    aside.append(...panel.childNodes);
  } else if (desktop) {
    aside.append(
      node("h2", "Paper stake breakdown"),
      node(
        "p",
        "Choose a market to inspect its quote legs and modeled stakes.",
        "preview-status",
      ),
    );
  }
  if (assumptionsOpen)
    document.querySelectorAll(".stake-panel details").forEach((element) => {
      element.open = true;
    });
  $("opportunity-count").textContent = String(items.length);
  const sourceExpired =
    state.source && state.source.clock_running !== false &&
    (state.source.age_seconds ?? 0) + (Date.now() - state.received) / 1000 >
      state.source.max_age_seconds;
  $("book-count").textContent = sourceExpired
    ? "0"
    : state.book_count === undefined
      ? "—"
      : String(state.book_count);
  $("quote-count").textContent = sourceExpired
    ? "0"
    : String(state.quote_count);
  $("revision").textContent = state.sequence < 0 ? "—" : String(state.sequence);
  $("visible-count").textContent = filtered.length + " shown";
  const empty = $("empty-state");
  empty.hidden = filtered.length > 0;
  if (!empty.hidden) {
    const stale =
      state.source?.freshness === "stale" ||
      (state.opportunities.length > 0 && items.length === 0);
    let title = "No arbitrage at this snapshot";
    let message = "New opportunities appear automatically as quotes arrive.";
    if (state.source?.mode === "historical") message = "Choose another replay time or inspect the recorded sportsbook prices.";
    if (!state.source) {
      title = "Connecting to the stream";
      message = "Current opportunities will appear here.";
    } else if (state.source.freshness === "waiting") {
      title = state.source.configured === false ? "Connect your sportsbook odds feed" : "Waiting for sportsbook odds";
      message = state.source.setup_message || "The worker will publish the first provider snapshot here.";
      if (state.source.configured_books?.length) message += " Selected sportsbooks: " + state.source.configured_books.map(book => book.name).join(", ") + ".";
    } else if (stale) {
      title = "Quotes have expired";
      message =
        "Waiting for a fresh snapshot. Expired opportunities are removed.";
    } else if (items.length) {
      title = "No opportunities match these filters";
      message =
        "Adjust the market, minimum return or search to see other opportunities.";
    }
    empty.replaceChildren(node("h3", title), node("p", message));
  }
  if (focusId)
    document
      .querySelector('[data-inspect="' + focusId + '"]')
      ?.focus({ preventScroll: true });
  updateStatus();
}

function apply(message) {
  if (message.type === "status") {
    state.connected = false;
    setConnection("Source unavailable", "unavailable");
    return;
  }
  if (message.type === "snapshot") {
    if (message.sequence < state.sequence) {
      socket?.send(JSON.stringify({ type: "resync" }));
      return;
    }
    state.opportunities = message.opportunities;
  } else if (message.type === "delta") {
    if (message.previous_sequence !== state.sequence) {
      socket?.send(JSON.stringify({ type: "resync" }));
      return;
    }
    const items = new Map(state.opportunities.map((item) => [item.id, item]));
    for (const id of message.removed) items.delete(id);
    for (const item of message.upserts) items.set(item.id, item);
    state.opportunities = [...items.values()].sort((a, b) => a.rank - b.rank);
  } else if (
    message.type === "heartbeat" &&
    message.sequence !== state.sequence
  ) {
    socket?.send(JSON.stringify({ type: "resync" }));
    return;
  }
  state.connected = true;
  state.sequence = message.sequence;
  state.source = message.source;
  state.received = Date.now();
  state.quote_count = message.quote_count;
  state.book_count = message.book_count ?? state.book_count;
  $("source-label").textContent = message.source.label;
  $("source-mode").textContent =
    message.source.mode === "historical" ? "Historical · No key needed" : message.source.configured === false ? "Provider setup required" : message.source.mode === "live" ? "Live provider" : "Recorded source";
  $("footer-source").textContent =
    message.source.mode === "live"
      ? "Provider quotes · paper analysis"
      : message.source.mode === "historical" ? "Historical prices · paper analysis" : "Recorded odds · paper analysis";
  $("as-of").textContent = message.source.mode === "historical" ? utcTime(message.source.logical_time) : clock(message.source.last_received_at);
  if (message.type !== "heartbeat") render();
  else updateStatus();
}

async function connect() {
  generation += 1;
  const current = generation;
  clearTimeout(reconnectTimer);
  if (socket) {
    socket.onclose = null;
    socket.close();
  }
  setConnection(
    state.sequence < 0 ? "Connecting" : "Reconnecting",
    "reconnecting",
  );
  try {
    const requested = new URLSearchParams(location.search).get("step");
    let response = await fetch("/api/opportunities" + (requested !== null ? "?step=" + encodeURIComponent(requested) : ""));
    if (response.status === 422 && requested !== null) response = await fetch("/api/opportunities");
    if (current !== generation) return;
    if (response.ok) {
      const data = await response.json();
      if (data.source.mode === "historical") {
        await loadArchive(undefined, data);
        return;
      }
    }
  } catch { /* The live socket handles backend outages and reconnects. */ }
  if (current !== generation) return;
  const protocol = location.protocol === "https:" ? "wss:" : "ws:";
  socket = new WebSocket(
    protocol +
      "//" +
      location.host +
      "/ws/opportunities" +
      (state.sequence >= 0 ? "?after=" + state.sequence : ""),
  );
  socket.onmessage = (event) => {
    if (current !== generation) return;
    try {
      apply(JSON.parse(event.data));
      reconnectDelay = 1000;
    } catch {
      setConnection("Stream error", "unavailable");
      socket.close();
    }
  };
  socket.onclose = () => {
    if (current !== generation) return;
    state.connected = false;
    setConnection("Reconnecting", "reconnecting");
    updateStatus();
    reconnectTimer = setTimeout(connect, reconnectDelay);
    reconnectDelay = Math.min(reconnectDelay * 2, 10000);
  };
  socket.onerror = () => {
    if (current === generation) socket.close();
  };
}

async function loadHistory(older = false) {
  $("history-status").textContent = "Loading snapshot history…";
  $("refresh-history").disabled = true;
  $("older-history").disabled = true;
  try {
    const response = await fetch(
      "/api/history?limit=15" +
        (older && historyBefore ? "&before=" + historyBefore : ""),
    );
    if (!response.ok) throw new Error("History unavailable");
    const data = await response.json();
    if (!older) $("history-rows").replaceChildren();
    for (const entry of data.entries) {
      const row = node("tr");
      row.append(
        node("td", String(entry.sequence)),
        node("td", clock(entry.as_of)),
        node("td", String(entry.quote_count), "numeric"),
        node("td", String(entry.opportunity_count), "numeric"),
      );
      $("history-rows").append(row);
    }
    historyBefore = data.next_before;
    $("older-history").hidden = data.entries.length < 15;
    $("history-status").textContent = $("history-rows").children.length
      ? ""
      : "No snapshots have been recorded yet.";
  } catch {
    $("history-status").textContent =
      "Snapshot history is unavailable. Select Refresh history to retry.";
  } finally {
    $("refresh-history").disabled = false;
    $("older-history").disabled = false;
  }
}
function changeView(view) {
  state.view = view;
  $("opportunities-view").hidden = view !== "opportunities";
  $("history-view").hidden = view !== "history";
  $("quotes-view").hidden = view !== "quotes";
  for (const name of ["opportunities", "history", "quotes"]) {
    $(name + "-tab").classList.toggle("active", name === view);
    $(name + "-tab").setAttribute("aria-pressed", String(name === view));
  }
  if (view === "history") loadHistory();
}
function utcTime(value) {
  return new Date(value).toISOString().replace("T", " ").slice(0, 19) + " UTC";
}
function renderQuotes(data) {
  const grouped = new Map();
  for (const quote of data.quotes?.quotes || []) {
    const key = quote.market.event_id + "/" + quote.sportsbook_id;
    if (!grouped.has(key)) grouped.set(key, {event: quote.market.event_id, book: quote.sportsbook_id, at: quote.observed_at, odds: {}});
    grouped.get(key).odds[quote.outcome_id] = quote.decimal_odds;
  }
  $("quote-rows").replaceChildren();
  for (const row of [...grouped.values()].sort((a, b) => (a.event + a.book).localeCompare(b.event + b.book))) {
    const tr = node("tr");
    const event = data.quotes.events[row.event];
    const name = node("td", data.quotes.book_names[row.book] || row.book);
    name.append(node("span", event.home_team + " vs " + event.away_team, "quote-event"));
    tr.append(name, ...["home", "draw", "away"].map(outcome => node("td", row.odds[outcome] || "—", "numeric")), node("td", utcTime(row.at)));
    $("quote-rows").append(tr);
  }
  $("quotes-status").textContent = grouped.size ? grouped.size + " sportsbook boards at this replay time." : "No quotes are available at this replay time.";
}
async function loadArchive(step, supplied) {
  const request = ++archiveRequest;
  $("archive-status").textContent = "Loading historical snapshot…";
  $("archive-previous").disabled = $("archive-next").disabled = true;
  try {
    let data = supplied;
    if (!data) {
      const response = await fetch("/api/opportunities?step=" + step);
      if (!response.ok) throw new Error("Snapshot unavailable");
      data = await response.json();
    }
    if (request !== archiveRequest) return;
    archive = data.archive;
    state.sequence = -1;
    state.selected = undefined;
    apply({...data, type: "snapshot"});
    $("archive-controls").hidden = false;
    $("quotes-tab").hidden = false;
    $("snapshot-label").textContent = "Selected replay time";
    $("quotes-label").textContent = "Recorded quotes";
    $("revision-label").textContent = "Replay snapshot";
    $("reconnect").textContent = "Reload archive";
    $("archive-step").max = archive.total_steps - 1;
    $("archive-step").value = archive.step;
    $("archive-step").setAttribute("aria-valuetext", utcTime(data.source.logical_time));
    $("archive-time").textContent = utcTime(data.source.logical_time);
    $("archive-position").textContent = (archive.step + 1) + " / " + archive.total_steps;
    $("archive-previous").disabled = archive.step === 0;
    $("archive-next").disabled = archive.step === archive.total_steps - 1;
    $("archive-status").textContent = "";
    $("archive-step").disabled = false;
    document.querySelector("#history-view .history-note").textContent = "Recorded replay snapshots, with availability and expiry evaluated against the selected historical clock.";
    renderQuotes(data);
    history.replaceState(null, "", "?step=" + archive.step);
  } catch {
    if (request !== archiveRequest) return;
    state.connected = false;
    $("archive-status").textContent = "Historical snapshot is unavailable. Select Reload archive to retry.";
    if (archive) {
      $("archive-step").value = archive.step;
      $("archive-previous").disabled = archive.step === 0;
      $("archive-next").disabled = archive.step === archive.total_steps - 1;
    }
    updateStatus();
  }
}
$("archive-step").onchange = () => loadArchive(Number($("archive-step").value));
$("archive-previous").onclick = () => loadArchive(archive.step - 1);
$("archive-next").onclick = () => loadArchive(archive.step + 1);
$("quotes-tab").onclick = () => changeView("quotes");
for (const id of ["search", "market-filter", "min-return"])
  $(id).addEventListener("input", render);
$("clear-filters").onclick = () => {
  $("search").value = "";
  $("market-filter").value = "all";
  $("min-return").value = "0";
  render();
};
$("reconnect").onclick = () => {
  reconnectDelay = 1000;
  connect();
};
$("opportunities-tab").onclick = () => changeView("opportunities");
$("history-tab").onclick = () => changeView("history");
$("refresh-history").onclick = () => loadHistory();
$("older-history").onclick = () => loadHistory(true);
matchMedia("(min-width:1120px)").addEventListener("change", render);
setInterval(() => {
  updateStatus();
  const remaining = currentItems().length;
  if (
    state.sequence >= 0 &&
    $("opportunity-count").textContent !== String(remaining)
  )
    render();
}, 1000);
render();
connect();
