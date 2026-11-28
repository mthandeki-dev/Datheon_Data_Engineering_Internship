// Ronaldo Tracker — cinematic scroll site
// Reads window.CR7_DATA (written by pipeline/load.py into data/data.js)
(function () {
  "use strict";

  /* ── utilities ─────────────────────────────────────────────────────── */
  const $  = (s, el = document) => el.querySelector(s);
  const $$ = (s, el = document) => [...el.querySelectorAll(s)];
  const fmt = (n) => (n === null || n === undefined ? "—" : Number(n).toLocaleString("en-ZA"));
  const esc = (s) => String(s).replace(/[&<>"]/g, (c) =>
    ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  const clamp = (v, lo = 0, hi = 1) => Math.min(hi, Math.max(lo, v));
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  /* ── per-team metadata (photos + periods + headline achievements) ───── */
  const TEAM_META = {
    "Sporting CP": {
      photo:    "images/lisbon-celebration.jpg",
      period:   "2002 – 2003",
      headline: "Where it all began — his first professional trophy",
      accent:   "#006c35",   // Sporting green
    },
    "Manchester United": {
      photo:    "images/free-kick-stance.jpg",
      period:   "2003 – 2009  ·  2021 – 22",
      headline: "Premier League × 3  ·  Champions League 2008  ·  Ballon d'Or 2008",
      accent:   "#da291c",   // United red
    },
    "Real Madrid": {
      photo:    "images/siu-lisbon.jpg",
      period:   "2009 – 2018",
      headline: "Champions League × 4  ·  La Liga × 2  ·  Ballon d'Or × 4",
      accent:   "#ffd100",   // Madrid gold
    },
    "Juventus": {
      photo:    "images/club-world-cup.jpg",
      period:   "2018 – 2021",
      headline: "Serie A × 2  ·  Coppa Italia  ·  Three consecutive Serie A titles",
      accent:   "#ffffff",   // Juve white
    },
    "Al Nassr": {
      photo:    "images/al-nassr-training.jpg",
      period:   "2023 – Present",
      headline: "Arab Club Champions Cup 2023  ·  Saudi Pro League 2025-26",
      accent:   "#ffd100",   // Al Nassr yellow
    },
    "Portugal": {
      photo:    "images/nations-league.jpg",
      period:   "2003 – Present",
      headline: "UEFA Euro 2016  ·  Nations League 2019  ·  Nations League 2025",
      accent:   "#cc0000",   // Portugal red
    },
  };

  /* ── scroll engine ─────────────────────────────────────────────────── */
  const progressBar  = $(".progress");
  const header       = $(".site-header");
  const pins         = $$("[data-pin]");
  const parallaxSecs = $$(".photo-bg");
  const scrubEl      = $("[data-scrub]");
  const careerTrack  = $("#career-track");
  const careerRight  = $("#career-right");
  let   ticking      = false;

  // Split the interlude sentence into individually-lightable words
  let scrubWords = [];
  if (scrubEl) {
    scrubEl.innerHTML = scrubEl.textContent.trim().split(/\s+/)
      .map((w) =>
        `<span class="w${/breathe|strike/i.test(w) ? " hot" : ""}">${esc(w)}</span>`)
      .join(" ");
    scrubWords = $$(".w", scrubEl);
  }

  // Active career panel index tracked across frames
  let currentCareerIdx = -1;

  function onScroll() {
    const vh  = window.innerHeight;
    const max = document.documentElement.scrollHeight - vh;
    progressBar.style.setProperty("--scroll", max > 0 ? window.scrollY / max : 0);
    header.classList.toggle("solid", window.scrollY > 40);

    pins.forEach((sec) => {
      const r = sec.getBoundingClientRect();
      const p = clamp(-r.top / (r.height - vh));
      sec.style.setProperty("--p", p.toFixed(4));

      // Interlude: light up scrub words one by one
      if (sec.id === "stance") {
        const lit = Math.round(clamp(p * 1.25) * scrubWords.length);
        scrubWords.forEach((w, i) => w.classList.toggle("on", i < lit));
      }

      // Career section: slide right panel track, update left info
      if (sec.id === "career" && careerTrack && careerRight) {
        const panels    = $$(".team-panel", careerTrack);
        const panelW    = careerRight.clientWidth;
        const distance  = (panels.length - 1) * panelW;
        careerTrack.style.transform = `translateX(${(-distance * p).toFixed(2)}px)`;

        // Which panel is centred on screen?
        const rawIdx = p * (panels.length - 1);
        const idx    = Math.min(Math.round(rawIdx), panels.length - 1);
        if (idx !== currentCareerIdx) {
          currentCareerIdx = idx;
          updateCareerLeft(idx);
        }
      }
    });

    // Parallax on photo-bg sections
    parallaxSecs.forEach((sec) => {
      const r = sec.getBoundingClientRect();
      sec.style.setProperty("--p", clamp((vh - r.top) / (vh + r.height)).toFixed(4));
    });

    ticking = false;
  }

  window.addEventListener("scroll", () => {
    if (!ticking) { ticking = true; requestAnimationFrame(onScroll); }
  }, { passive: true });
  window.addEventListener("resize", onScroll);

  /* ── chapter dots + reveal on scroll ──────────────────────────────── */
  const sections = $$("main > section[data-title]");
  const dotsNav  = $(".dots");
  dotsNav.innerHTML = sections.map((s) =>
    `<a href="#${s.id}" aria-label="${esc(s.dataset.title)}">` +
    `<span>${esc(s.dataset.title)}</span></a>`).join("");
  const dotFor = (id) => $(`a[href="#${id}"]`, dotsNav);

  new IntersectionObserver((entries) => {
    entries.forEach((e) => {
      if (!e.isIntersecting) return;
      $$("a", dotsNav).forEach((a) => a.classList.remove("active"));
      dotFor(e.target.id)?.classList.add("active");
    });
  }, { rootMargin: "-50% 0px -50% 0px" }).observe
    ? sections.forEach((s) =>
        new IntersectionObserver((entries) => {
          entries.forEach((e) => {
            if (!e.isIntersecting) return;
            $$("a", dotsNav).forEach((a) => a.classList.remove("active"));
            dotFor(e.target.id)?.classList.add("active");
          });
        }, { rootMargin: "-50% 0px -50% 0px" }).observe(s))
    : null;

  const revealObs = new IntersectionObserver((entries, obs) => {
    entries.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); obs.unobserve(e.target); }
    });
  }, { threshold: 0.15 });
  $$(".reveal").forEach((el) => revealObs.observe(el));

  /* ── tilt cards + lightbox ─────────────────────────────────────────── */
  if (!reduceMotion) {
    $$(".tilt").forEach((card) => {
      const base = getComputedStyle(card).getPropertyValue("--r") || "0deg";
      card.addEventListener("pointermove", (ev) => {
        const r = card.getBoundingClientRect();
        const x = (ev.clientX - r.left) / r.width  - 0.5;
        const y = (ev.clientY - r.top)  / r.height - 0.5;
        card.style.transform =
          `rotate(${base}) perspective(800px) rotateY(${x * 14}deg) rotateX(${-y * 14}deg) scale(1.03)`;
        card.style.zIndex = 2;
      });
      card.addEventListener("pointerleave", () => {
        card.style.transform = ""; card.style.zIndex = "";
      });
    });
  }

  const lightbox = $("#lightbox");
  const lbImg    = $("img", lightbox);
  document.addEventListener("click", (e) => {
    const img = e.target.closest("[data-zoom]");
    if (img) { lbImg.src = img.src; lbImg.alt = img.alt; lightbox.hidden = false; }
    else if (e.target.closest("#lightbox")) lightbox.hidden = true;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") lightbox.hidden = true;
  });

  // Initial layout pass before any scroll event fires
  onScroll();

  /* ── no data guard ─────────────────────────────────────────────────── */
  const data = window.CR7_DATA;
  if (!data) {
    $("#no-data").hidden = false;
    $("#live-pill").textContent = "No data yet";
    return;
  }

  /* ══════════════════════════════════════════════════════════════════════
     DATA SECTION — everything below reads from window.CR7_DATA
     ══════════════════════════════════════════════════════════════════════ */

  const totals = data.totals;
  const fmt2   = (n) => (n === null || n === undefined || String(n) === "" ? "—" : fmt(n));

  // career_goals was added in a later pipeline version.
  // If the loaded data.js pre-dates that change, fall back to the API total
  // so the counter always shows something sensible.
  if (totals.career_goals == null) {
    totals.career_goals = totals.goals;
  }

  /* ── animated count-up numbers ────────────────────────────────────── */
  function countUp(el, target) {
    if (reduceMotion || !target) { el.textContent = fmt(target); return; }
    const start = performance.now(), dur = 1600;
    (function tick(now) {
      const t = Math.min((now - start) / dur, 1);
      el.textContent = fmt(Math.round(target * (1 - Math.pow(1 - t, 4))));
      if (t < 1) requestAnimationFrame(tick);
    })(start);
  }

  const countObs = new IntersectionObserver((entries, obs) => {
    entries.forEach((e) => {
      if (e.isIntersecting) {
        countUp(e.target, totals[e.target.dataset.count]);
        obs.unobserve(e.target);
      }
    });
  }, { threshold: 0.5 });
  $$("[data-count]").forEach((el) => countObs.observe(el));

  // Seasons covered line
  const covered = totals.seasons_covered || [];
  const seasonLabel = (s) => `${s}/${String(s + 1).slice(2)}`;
  $("#seasons-line").textContent = covered.length
    ? `Seasons covered by the API: ${covered.map(seasonLabel).join(", ")}`
    : "Seasons covered: —";

  // Last updated timestamp
  $("#updated").textContent = new Date(data.generated_at)
    .toLocaleString("en-ZA", { dateStyle: "medium", timeStyle: "short" });

  // Change badge (shows if goals/assists went up since last run)
  const ch = data.last_change;
  if (ch && (ch.goals_diff > 0 || ch.assists_diff > 0)) {
    const parts = [];
    if (ch.goals_diff > 0)   parts.push(`+${ch.goals_diff} goal${ch.goals_diff === 1 ? "" : "s"}`);
    if (ch.assists_diff > 0) parts.push(`+${ch.assists_diff} assist${ch.assists_diff === 1 ? "" : "s"}`);
    const badge = $("#change-badge");
    badge.textContent = `⚽ ${parts.join(" · ")} since the last update`;
    badge.hidden = false;
  }

  /* ═══════════════════════════════════════════════════════════════════
     02  CAREER BY TEAM — the split horizontal scroll section
     Left panel: static heading + animated team name/stats
     Right panel: team photo cards that slide across as you scroll
     ═══════════════════════════════════════════════════════════════════ */

  // Build the ordered list of teams using TEAM_META order,
  // then fall back to data.teams for any extra teams
  const metaOrder  = Object.keys(TEAM_META);
  const teamLookup = Object.fromEntries((data.teams || []).map((t) => [t.team, t]));
  const panelTeams = [
    ...metaOrder.filter((name) => teamLookup[name] || TEAM_META[name]),
    ...(data.teams || []).filter((t) => !TEAM_META[t.team]).map((t) => t.team),
  ];

  // Inject left-panel info blocks (one per team, stacked, toggled by JS)
  const infoWrap = $("#career-info-wrap");
  panelTeams.forEach((name) => {
    const meta = TEAM_META[name] || {};
    const div  = document.createElement("div");
    div.className = "career-info";
    div.dataset.team = name;
    div.innerHTML =
      `<div class="career-team-label">${esc(name)}</div>` +
      `<div class="career-period">${esc(meta.period || "")}</div>` +
      `<div class="career-headline">${esc(meta.headline || "")}</div>`;
    infoWrap.appendChild(div);
  });

  // Inject right-panel team cards
  const track = $("#career-track");
  panelTeams.forEach((name) => {
    const meta  = TEAM_META[name] || {};
    const stats = teamLookup[name] || {};
    const goals   = stats.goals   !== undefined ? stats.goals   : null;
    const assists = stats.assists !== undefined ? stats.assists : null;
    const trophies = (stats.club_trophies || 0) + (stats.country_trophies || 0);

    const article = document.createElement("article");
    article.className = "team-panel";
    article.setAttribute("aria-label", name);
    article.innerHTML =
      `<img class="team-panel-bg" src="${esc(meta.photo || "")}" alt="${esc(name)}" loading="lazy">` +
      `<div class="team-panel-shade"></div>` +
      `<div class="team-panel-accent" style="--accent:${esc(meta.accent || "var(--yellow)")}"></div>` +
      `<div class="team-panel-content">` +
        `<div class="team-panel-name">${esc(name)}</div>` +
        `<div class="team-panel-period">${esc(meta.period || "")}</div>` +
        `<div class="team-panel-stats">` +
          statItem(fmt2(goals),   "Goals") +
          statItem(fmt2(assists), "Assists") +
          (trophies ? statItem(trophies, "Trophies") : "") +
          (stats.ballon_dors ? statItem(stats.ballon_dors, "Ballon d'Ors") : "") +
        `</div>` +
      `</div>`;
    track.appendChild(article);
  });

  function statItem(val, label) {
    return `<div class="team-stat-item">` +
      `<div class="team-stat-num">${esc(String(val))}</div>` +
      `<div class="team-stat-label">${esc(label)}</div>` +
      `</div>`;
  }

  // Inject panel-progress dots
  const dotsEl = $("#panel-dots");
  panelTeams.forEach((name, i) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.role = "tab";
    btn.setAttribute("aria-label", name);
    btn.title = name;
    if (i === 0) btn.classList.add("active");
    // Clicking a dot scrolls to the right offset within the career section
    btn.addEventListener("click", () => scrollToCareerPanel(i));
    dotsEl.appendChild(btn);
  });

  function scrollToCareerPanel(idx) {
    const sec = $("#career");
    if (!sec) return;
    const secRect  = sec.getBoundingClientRect();
    const scrollLen = sec.offsetHeight - window.innerHeight;  // the extra scroll room
    const targetY   = window.scrollY + secRect.top +
                      (idx / (panelTeams.length - 1)) * scrollLen;
    window.scrollTo({ top: Math.max(0, targetY), behavior: "smooth" });
  }

  // Update left panel when active card changes (called from scroll engine)
  let careerBigAnim = null;
  function updateCareerLeft(idx) {
    const name   = panelTeams[idx];
    const stats  = teamLookup[name] || {};
    const goals  = stats.goals !== undefined ? stats.goals : null;

    // Toggle info blocks
    $$(".career-info", infoWrap).forEach((el, i) =>
      el.classList.toggle("active", i === idx));

    // Toggle dots
    $$("button", dotsEl).forEach((btn, i) =>
      btn.classList.toggle("active", i === idx));

    // Animate the big goal number on the left
    const bigNum   = $("#career-big-num");
    const bigLabel = $("#career-big-label");
    bigLabel.textContent = "Goals";

    if (goals === null || goals === undefined) {
      bigNum.textContent = "—";
      return;
    }
    if (reduceMotion) { bigNum.textContent = fmt(goals); return; }

    // Abort any in-flight animation
    if (careerBigAnim) cancelAnimationFrame(careerBigAnim);
    const target = Number(goals);
    const start  = performance.now();
    const dur    = 900;
    (function tick(now) {
      const t = Math.min((now - start) / dur, 1);
      bigNum.textContent = fmt(Math.round(target * (1 - Math.pow(1 - t, 3))));
      if (t < 1) careerBigAnim = requestAnimationFrame(tick);
    })(start);
  }

  // Activate the first panel immediately
  updateCareerLeft(0);

  /* ═══════════════════════════════════════════════════════════════════
     03  SEASON BY SEASON
     ═══════════════════════════════════════════════════════════════════ */
  const seasons    = data.seasons || [];
  const seasonList = [...new Set(seasons.map((r) => r.season))].sort((a, b) => b - a);
  const tabsEl     = $(".season-tabs");
  const barsEl     = $("#season-bars");

  function showSeason(season) {
    $$("button", tabsEl).forEach((b) =>
      b.setAttribute("aria-selected", String(+b.dataset.season === season)));
    const rows = seasons.filter((r) => r.season === season)
                        .sort((a, b) => b.goals - a.goals);
    const sum  = (k) => rows.reduce((t, r) => t + (r[k] || 0), 0);
    $("#season-goals").textContent   = sum("goals");
    $("#season-assists").textContent = sum("assists");
    $("#season-apps").textContent    = sum("appearances");

    const top = Math.max(1, ...rows.map((r) => Math.max(r.goals, r.assists)));
    barsEl.innerHTML = rows.length
      ? rows.map((r) => `
          <div class="bar-row">
            <div class="who">
              <b>${esc(r.competition)}</b>
              <small>${esc(r.team)} · ${r.appearances} games</small>
            </div>
            <div class="bars">
              <div class="bar g" data-w="${(r.goals   / top) * 100}"><em>${r.goals}</em></div>
              <div class="bar a" data-w="${(r.assists / top) * 100}"><em>${r.assists}</em></div>
            </div>
          </div>`).join("")
      : `<p class="empty">No games recorded for this season.</p>`;

    // Grow the bars on the next frame so the CSS transition plays
    requestAnimationFrame(() => requestAnimationFrame(() =>
      $$(".bar", barsEl).forEach((b) => {
        b.style.width = `max(${b.dataset.w}%, 34px)`;
      })));
  }

  if (seasonList.length) {
    tabsEl.innerHTML = seasonList.map((s) =>
      `<button type="button" role="tab" data-season="${s}">${seasonLabel(s)}</button>`).join("");
    tabsEl.addEventListener("click", (e) => {
      const btn = e.target.closest("button");
      if (btn) showSeason(+btn.dataset.season);
    });
    // Only animate bars once the section scrolls into view
    new IntersectionObserver((entries, obs) => {
      if (entries[0].isIntersecting) { showSeason(seasonList[0]); obs.disconnect(); }
    }, { threshold: 0.3 }).observe($(".season-board"));
  } else {
    barsEl.innerHTML = `<p class="empty">No season data yet.</p>`;
  }

  /* ═══════════════════════════════════════════════════════════════════
     04  BALLON D'OR  — timeline lights up at screen centre
     ═══════════════════════════════════════════════════════════════════ */
  const honours  = data.honours;
  const timeline = $("#ballon-timeline");
  timeline.innerHTML = honours.ballon_dors
    .map((b) => `<li><div class="year">${b.year}</div><div class="club">${esc(b.team)}</div></li>`)
    .join("");

  const yearObs = new IntersectionObserver((entries) => {
    entries.forEach((e) =>
      e.target.classList.toggle("active",
        e.isIntersecting || e.boundingClientRect.top < 0));
  }, { rootMargin: "-45% 0px -45% 0px" });
  $$("li", timeline).forEach((li) => yearObs.observe(li));

  /* ═══════════════════════════════════════════════════════════════════
     05  CLUB TROPHIES  — grid of cards
     ═══════════════════════════════════════════════════════════════════ */
  const clubs      = Object.entries(honours.club_trophies);
  const totalTroph = clubs.reduce((t, [, l]) => t + l.length, 0);
  $("#club-total-line").textContent = `${totalTroph} club trophy${totalTroph !== 1 ? "ies" : "y"}`;

  const trophyGrid = $("#trophy-grid");
  trophyGrid.innerHTML = clubs.map(([club, list]) =>
    `<div class="trophy-card">` +
      `<div class="trophy-card-club">${esc(club)}</div>` +
      `<div class="trophy-card-count">${list.length}</div>` +
      `<ul>${list.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` +
    `</div>`).join("");

  /* ═══════════════════════════════════════════════════════════════════
     06  FOR PORTUGAL
     ═══════════════════════════════════════════════════════════════════ */
  const countryItems = Object.entries(honours.country_trophies)
    .flatMap(([team, list]) => list.map((t) => ({ team, t })));

  $("#country-list").innerHTML =
    `<div class="country-big">${countryItems.length}</div>` +
    countryItems.map(({ team, t }) => {
      const year = (t.match(/\d{4}/) || [""])[0];
      return `<div class="country-item reveal in">` +
        `<b>${esc(t.replace(year, "").trim())}</b>` +
        `<span>${esc(team)} · ${year}</span>` +
        `</div>`;
    }).join("");

  /* ═══════════════════════════════════════════════════════════════════
     07  STILL COUNTING  — SVG line chart of goals per pipeline run
     ═══════════════════════════════════════════════════════════════════ */
  const hist  = data.history || [];
  const chart = $("#chart");

  if (hist.length < 2) {
    chart.innerHTML =
      `<p class="empty">The line appears after the pipeline has run at least twice.</p>`;
  } else {
    const W = 800, H = 300, P = 46;
    const vals = hist.map((h) => h.goals);
    const lo   = Math.min(...vals);
    const hi   = Math.max(...vals);
    const span = Math.max(hi - lo, 1);
    const x    = (i) => P + (i * (W - 2 * P)) / (hist.length - 1);
    const y    = (v) => H - P - ((v - lo) / span) * (H - 2 * P);
    const day  = (d) => new Date(d).toLocaleDateString("en-ZA",
                   { day: "numeric", month: "short" });
    const pts  = hist.map((h, i) => `${x(i)},${y(h.goals)}`).join(" ");
    const area = `${x(0)},${H - P} ${pts} ${x(hist.length - 1)},${H - P}`;

    chart.innerHTML = `
      <svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Goals per pipeline run">
        <defs>
          <linearGradient id="fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0"   stop-color="#ffd100" stop-opacity=".35"/>
            <stop offset="1"   stop-color="#ffd100" stop-opacity="0"/>
          </linearGradient>
        </defs>
        <line x1="${P}" y1="${H-P}" x2="${W-P}" y2="${H-P}" stroke="#2a2f3a"/>
        <polygon points="${area}" fill="url(#fill)"/>
        <polyline class="line" points="${pts}"
          fill="none" stroke="#ffd100" stroke-width="4" stroke-linejoin="round"
          pathLength="1" stroke-dasharray="1" stroke-dashoffset="1"/>
        ${hist.map((h, i) =>
          `<circle cx="${x(i)}" cy="${y(h.goals)}" r="6"
            fill="#07080b" stroke="#ffd100" stroke-width="3">
            <title>${day(h.date)}: ${fmt(h.goals)} goals, ${fmt(h.assists)} assists</title>
          </circle>`).join("")}
        <text x="${P}"   y="${y(hi) - 14}" fill="#8f9ab0" font-size="14">${fmt(hi)} goals</text>
        <text x="${P}"   y="${H-P+24}"     fill="#8f9ab0" font-size="13">${day(hist[0].date)}</text>
        <text x="${W-P}" y="${H-P+24}"     fill="#8f9ab0" font-size="13" text-anchor="end">
          ${day(hist[hist.length - 1].date)}</text>
      </svg>`;

    const line = $(".line", chart);
    const draw = () => {
      line.style.transition = "stroke-dashoffset 2s cubic-bezier(.2,.7,.2,1)";
      line.style.strokeDashoffset = "0";
    };
    if (reduceMotion) {
      line.style.strokeDashoffset = "0";
    } else {
      new IntersectionObserver((entries, obs) => {
        if (entries[0].isIntersecting) { draw(); obs.disconnect(); }
      }, { threshold: 0.4 }).observe(chart);
    }
  }

})();
