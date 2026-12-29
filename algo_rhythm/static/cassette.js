// The presenter is a read-only consumer of the same pulse window as the garden.
// No audio context, analyser, image loads, or timers on host and guest devices.
function cassetteDisplay() {
  "use strict";
  const tones = {
    chill: ["#68d1bf", "#e39ab9", 0.36],
    sad: ["#438e93", "#c57193", 0.27],
    romantic: ["#d86f99", "#68d1bf", 0.43],
    groove: ["#d86f99", "#68d1bf", 0.65],
    party: ["#68d1bf", "#d86f99", 0.88],
    peak: ["#ee89ad", "#68d1bf", 1],
    devotional: ["#68d1bf", "#e39ab9", 0.32],
  };
  const cv = $("lights"),
    c = cv.getContext("2d"),
    tape = $("tapeBox"),
    wheels = tape.querySelectorAll(".reel");
  const screen = $("v-presenter"),
    still = $("still"),
    media = window.matchMedia?.("(prefers-reduced-motion: reduce)");
  let raf = 0,
    previous = 0,
    elapsed = 0,
    rotation = 0,
    energy = 0.55,
    room = 0,
    mode = 2,
    ink,
    tone;
  let active = false,
    paused = false,
    frozen = false,
    at = 0,
    bpm = 0,
    pulse,
    server = 0,
    blend = 0;
  let track,
    shown = false,
    until = 0,
    lastLabel,
    stillKey;

  function meter(c, t, e, pulse, hook) {
    c.save();
    c.translate(789, 652);
    c.fillStyle = c.strokeStyle;
    for (let i = 0; i < 66; i++) {
      const a = Math.sin(i * 0.16 - t * 2.7),
        b = Math.cos(0.38 * i + t * 2.3);
      const h = 4 + (a * a * 0.55 + b * b * 0.45) * (15 + e * 19 + hook * 17 + pulse * 14);
      c.globalAlpha = 0.35 + 0.6 * (0.5 + 0.5 * Math.cos(i * 0.23 - t * 3));
      c.fillRect(i * 6, -h * 0.5, 3, h);
    }
    c.restore();
  }
  function paint(c, t, e, mode, ink, hit, down, hook) {
    const sin = Math.sin,
      cos = Math.cos,
      pi = Math.PI;
    const force = (hit * 0.5 + down * 0.5) * e;
    c.clearRect(0, 0, 1280, 720);
    c.save();
    c.strokeStyle = ink;
    c.fillStyle = ink;
    c.globalCompositeOperation = "lighter";
    if (!mode) {
      // A thin ribbon unwinds behind the cassette, widening into fans on downbeats.
      const flex = 30 + e * 74 + force * 30 + hook * 31;
      for (let i = 0; i < 36; i++) {
        const u = i / 35 - 0.5,
          f = t * (0.65 + 0.7 * e) + u * 2.7;
        c.globalAlpha = 0.16 + 0.32 * (0.5 + 0.5 * sin(i * 0.7 + t * 2));
        c.lineWidth = i % 9 === 0 ? 2.6 : 1.15;
        c.beginPath();
        c.moveTo(-30, 620 + 30 * cos(f + u) + u * 32);
        c.bezierCurveTo(305, 515 + flex * sin(f) * 0.8, 399, 630 + flex * cos(f + u * 3), 570, 468 + u * 40);
        c.bezierCurveTo(
          735,
          330 + flex * cos(f + 1),
          530 + flex * sin(f),
          78 + u * 50,
          810,
          128 + flex * cos(f + 1.7),
        );
        c.bezierCurveTo(
          1040,
          160 + flex * sin(f),
          1180,
          490 + flex * cos(f),
          1310,
          205 + flex * sin(f + u * 4),
        );
        c.stroke();
      }
    } else {
      // Project a moving stack of twisted loops. Each section has its own tilt and radius.
      c.translate(904, 348);
      const rot = t * 0.37 + 0.12 * sin(t),
        twist = 1.72 + sin(t * 0.48) * 0.92 + hook * 0.42;
      const n = mode === 2 ? 44 : 56,
        r = 206 + force * 12 + hook * 15;
      for (let j = 0; j < n; j++) {
        const a = j / (n - 1),
          u = (a - 0.5) * 2,
          angle =
            mode === 2 ? -0.18 + 0.22 * sin(t * 0.57) + u * (0.57 + 0.2 * cos(t * 0.54)) : rot + u * twist;
        const ca = cos(angle),
          sa = sin(angle),
          w =
            mode === 2
              ? 307 + 22 * sin(t * 0.87 + u * 4) + force * 10 + hook * 12
              : r * (1 + 0.18 * cos(u * 3.8 + t * 0.92)),
          h =
            mode === 2
              ? 193 + 46 * cos(3.2 * u - t * 0.82) + hook * 18
              : r * (0.48 + 0.3 * sin(u * 3.7 - t * 0.87));
        const x = mode === 2 ? 13 * sin(t * 0.8 + u * 2) : 61 * sin(u * 2.3 + t * 0.64),
          y = mode === 2 ? 23 * sin(u * 3 + t * 0.61) : 117 * u + 34 * cos(t * 0.87 + u * 2.5);
        c.globalAlpha = 0.22 + 0.56 * Math.pow(0.5 + 0.5 * cos(12 * a - t * 2), 3);
        c.lineWidth = 1.35 + 1.15 * Math.pow(0.5 + 0.5 * sin(18 * a + t * 3), 4);
        c.beginPath();
        c.ellipse(x, y, w, h, angle, 0, 2 * pi);
        c.stroke();
        if (j % 4 === 0) {
          const phi = t * 1.7 + u * 1.5,
            v = w * cos(phi),
            z = h * sin(phi);
          c.beginPath();
          c.arc(x + v * ca - z * sa, y + v * sa + z * ca, 2.8 + force * 1.5, 0, pi * 2);
          c.fill();
        }
      }
      c.translate(-904, -348);
    }
    c.globalAlpha = 1;
    meter(c, t, e, force, hook);
    c.restore();
    return force;
  }
  // Ignore events ahead of the playhead. Revert to a tempo pulse if analysis is unavailable.
  function decay(times, pos, period, speed) {
    if (!times?.length) return Math.exp(-speed * ((pos / period) % 1));
    for (let i = times.length - 1; i >= 0; i--) {
      if (times[i] <= pos) return Math.exp((-speed * (pos - times[i])) / period);
    }
    return 0;
  }
  // Two consecutive five-second windows with sustained frame misses fall back
  // to a still. Keep no frame history, and allow a manual retry on the TV.
  let start = 0, frames = 0, slow = 0, misses = 0, hostStill = false;
  function setFrozen(value) {
    frozen = value;
    still.setAttribute("aria-pressed", String(frozen));
    still.textContent = frozen ? "Resume motion" : "Still";
  }
  function moving() {
    return active && !document.hidden && !paused && !hostStill && !frozen && !media?.matches;
  }
  function frame(now) {
    raf = 0;
    if (!active || document.hidden || !c) return;
    const dt = previous ? Math.max(0, Math.min(0.05, (now - previous) / 1000)) : 0;
    if (previous && moving()) {
      frames++;
      if (now - previous > 20) slow++;
      if (now - start >= 5000) {
        misses = slow > frames * 0.05 ? misses + 1 : 0;
        if (misses >= 2) setFrozen(true);
        frames = slow = 0;
        start = now;
      }
    }
    previous = now;
    const pos = server + (paused ? 0 : (now - at) / 1000);
    const period = 60 / bpm;
    const hit = decay(pulse?.beats, pos, period, 5.6);
    const down = decay(pulse?.downbeats, pos, period * 4, 8.4);
    room *= Math.exp(-dt * 1.5);
    let hook = Math.max(blend, room);
    for (const event of pulse?.drops || []) {
      if (event.t <= pos && event.kind !== "phrase") hook = Math.max(hook, 1 - (pos - event.t) / 1.8);
    }
    const singing = pulse?.sung?.some(range => pos >= range[0] && pos < range[1]);
    energy += (tone[2] + (singing ? 0.06 : 0) - energy) * Math.min(dt * 3, 1);
    elapsed += dt * (0.44 + 1.08 * energy);
    rotation += dt / period;
    const force = paint(c, elapsed, energy, mode, ink, hit, down, hook);
    if (mode !== 1) {
      const y = 10 * Math.sin(elapsed * 1.35) - 5 * force - 9 * hook;
      tape.style.transform =
        "translateY(" +
        y +
        "px) rotate(" +
        (-9 + 3.7 * Math.sin(elapsed * 0.8) + hook * 3) +
        "deg) scale(" +
        (1 + 0.019 * force + 0.022 * hook) +
        ")";
      wheels.forEach((wheel, i) => (wheel.style.transform = "rotate(" + rotation * (i ? 29 : 34) + "deg)"));
    }
    if (moving()) raf = requestAnimationFrame(frame);
  }
  function refresh() {
    if (raf) cancelAnimationFrame(raf);
    raf = previous = frames = slow = misses = 0;
    start = performance.now();
    if (active && !document.hidden) frame(performance.now());
  }
  document.addEventListener("visibilitychange", refresh);
  media?.addEventListener?.("change", refresh);
  still.onclick = () => {
    setFrozen(!frozen);
    refresh();
  };

  function label(id, text, width, size) {
    const node = $(id);
    node.textContent = text;
    node.setAttribute("font-size", size);
    const length = node.getComputedTextLength?.();
    if (length > width) node.setAttribute("font-size", (size * width) / length);
  }
  function update(s, world, signal, mood) {
    const n = s.now;
    active = !!world && !!n && (s.status === "playing" || s.status === "paused");
    screen.classList.toggle("deck-mode", active);
    $("deck").hidden = $("deckSession").hidden = still.hidden = !active;
    if (!active) {
      $("deckMemory").hidden = true;
      $("deckMemory").textContent = "";
      screen.classList.remove("with-memory", "blending", "fusion");
      $("now").style.removeProperty("--title-size");
      lastLabel = null;
      if (raf) refresh();
      stillKey = null;
      if (!n) track = null;
      return;
    }
    hostStill = !!s.screen?.still;
    still.hidden = hostStill || !!media?.matches;
    at = performance.now();
    pulse = signal;
    server = pulse?.server_s ?? s.playhead ?? s.position_s ?? 0;
    bpm = pulse?.bpm || n.bpm || 100;
    const tempo = n.bpm > 0 ? n.bpm + " BPM" : "";
    if ($("deckTempo").textContent !== tempo) $("deckTempo").textContent = tempo;
    paused = s.status !== "playing" || !!s.trivia;
    blend = s.mixing ? Math.sin(Math.PI * s.mixing.progress) * 0.85 : 0;
    mode = world === "reels" ? 0 : world === "orbit" ? 1 : 2;
    tape.hidden = mode === 1;
    screen.classList.toggle("fusion", mode === 2);
    screen.classList.toggle("blending", !!s.mixing);
    const key = (n.track_number || 0) + "/" + n.name;
    if (key !== track) {
      track = key;
      shown = false;
      until = 0;
    }
    const [title, film] = split(n.name);
    const number = String(n.track_number || 1).padStart(2, "0");
    const pick = pickLabel(n);
    const sig = JSON.stringify([key, pick, mood, s.status, world, !!s.mixing]);
    if (sig !== lastLabel) {
      lastLabel = sig;
      $("deckSession").textContent = mood + "  /  " + number;
      label("note", title, 462, 44);
      label("tape", (n.request ? pick : film || mood).toUpperCase(), 393, 22);
      $("trackNo").textContent = "TRACK " + number;
      $("now").style.setProperty("--title-size", Math.min(9, Math.max(3.1, 133 / title.length)) + "vw");
    }
    // The pulse only looks a few seconds ahead. Allow a bounded wait for the first hook.
    const hook = pulse?.drops?.some((d) => d.kind === "hook" && server >= d.t && server - d.t < 1.6);
    if (
      n.memory &&
      !shown &&
      !paused &&
      !s.mixing &&
      (hook || s.position_s >= 20 || (!pulse && s.position_s >= 4))
    ) {
      shown = true;
      until = server + 7;
      $("deckMemory").textContent = "“" + n.memory + "”";
    }
    const visible = !!n.memory && shown && server < until && !s.trivia && !s.mixing;
    $("deckMemory").hidden = !visible;
    screen.classList.toggle("with-memory", visible);
    if (!n.memory) {
      shown = false;
      until = 0;
      $("deckMemory").textContent = "";
    }
    if (tone !== tones[mood] && c) {
      tone = tones[mood] || tones.groove;
      ink = c.createLinearGradient(603, 480, 1190, 211);
      [tone[0], tone[1], "#68d1bf", tone[0], tone[1]].forEach((v, i) => ink.addColorStop(i / 4, v));
    }
    if (moving()) {
      if (!raf) refresh();
    } else if (raf || stillKey !== sig) refresh();
    stillKey = sig;
  }
  update.tap = () => { room = Math.min(1, room + 0.15); };   // the room's taps swell the same light a hook does
  return update;
}
