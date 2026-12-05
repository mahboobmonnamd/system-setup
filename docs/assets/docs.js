(() => {
  const script = document.currentScript;
  document.documentElement.classList.add("js");
  const toggle = document.querySelector(".nav-toggle");
  const nav = document.querySelector(".sidebar");
  if (toggle && nav) toggle.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    toggle.setAttribute("aria-expanded", String(open));
  });
  const filter = document.querySelector("#doc-filter");
  if (filter) filter.addEventListener("input", () => {
    const value = filter.value.toLowerCase().trim();
    document.querySelectorAll(".sidebar a").forEach(link => {
      link.hidden = !link.textContent.toLowerCase().includes(value);
    });
  });
  document.querySelectorAll(".next-step").forEach(button => {
    button.addEventListener("click", () => {
      const next = document.getElementById(button.dataset.next);
      if (!next) return;
      button.closest("details").open = false;
      next.open = true;
      next.querySelector("summary").focus({preventScroll: true});
      next.scrollIntoView({block: "start"});
    });
  });
  // Direct deep links open the addressed step rather than making readers find it again.
  function openLinkedStep() {
    const id = location.hash.slice(1);
    if (!/^step-[0-9]+$/.test(id)) return;
    const target = document.getElementById(id);
    if (target && target.tagName === "DETAILS") {
      document.querySelectorAll(".steps details").forEach(step => { step.open = step === target; });
      target.scrollIntoView({block: "start"});
    }
  }
  if (location.hash) openLinkedStep();
  window.addEventListener("hashchange", openLinkedStep);

  const search = document.querySelector("#global-search");
  const results = document.querySelector("#search-results");
  const status = document.querySelector("#search-status");
  document.addEventListener("keydown", event => {
    if (event.code !== "KeyK" || !event.altKey || event.metaKey || event.ctrlKey || event.shiftKey ||
        (event.target instanceof Element && event.target.matches("input,textarea,[contenteditable=true]"))) return;
    event.preventDefault();
    if (search) search.focus();
    else {
      const link = document.querySelector('.topbar .brand');
      if (link) location.href = link.href + "#global-search";
    }
  });
  if (search && results && status) {
    const indexURL = new URL("search-index.json", script.src);
    if (script.dataset.searchVersion) indexURL.searchParams.set("v", script.dataset.searchVersion);
    let entries = null;
    let generation = 0;
    const index = () => entries || (entries = fetch(indexURL).then(response => {
      if (!response.ok) throw Error("Search unavailable");
      return response.json();
    }).catch(error => { entries = null; throw error; }));
    const originalStatus = status.textContent;
    async function show() {
      const request = ++generation;
      const q = search.value.toLowerCase().trim();
      results.replaceChildren();
      if (!q) { results.hidden = true; status.textContent = originalStatus; return; }
      status.textContent = "Searching…";
      try {
        const data = await index();
        if (request !== generation) return;
        const terms = q.split(/\s+/);
        const ranked = data.map(entry => {
          const title = (entry.title + " " + entry.section).toLowerCase();
          const body = entry.text.toLowerCase();
          if (!terms.every(term => (title + " " + body).includes(term))) return null;
          return {entry, score: (title.includes(q) ? 90 : 0) + (body.includes(q) ? 40 : 0) +
            terms.filter(term => title.includes(term)).length * 15};
        }).filter(Boolean).sort((a,b) => b.score-a.score);
        status.textContent = ranked.length ? "Showing " + Math.min(12, ranked.length) + " of " + ranked.length + " matching sections" : "No matches. Try fewer words or a command name.";
        results.hidden = ranked.length === 0;
        ranked.slice(0,12).forEach(({entry}) => {
          const a = document.createElement("a");
          // The index is generated only from local documentation paths.
          a.href = entry.url;
          a.className = "search-result";
          const title = document.createElement("strong");
          title.textContent = entry.section;
          const context = document.createElement("small");
          context.textContent = entry.title + " · " + entry.url.split("#")[0];
          const text = document.createElement("span");
          const lower = entry.text.toLowerCase();
          const hit = Math.max(0, lower.includes(q) ? lower.indexOf(q) : lower.indexOf(terms[0]));
          const start = Math.max(0, hit - 55);
          text.textContent = (start ? "…" : "") + entry.text.slice(start, start + 180) + (start+180 < entry.text.length ? "…" : "");
          a.append(title, context, text);
          results.append(a);
        });
      } catch {
        if (request === generation) status.textContent = "Search could not load. Use the direct command links below.";
      }
    }
    search.addEventListener("input", show);
    search.form.addEventListener("submit", event => { event.preventDefault(); show(); });
    const initial = new URLSearchParams(location.search).get("q");
    if (initial) { search.value = initial; show(); }
    if (location.hash === "#global-search") search.focus();
  }

  if (!navigator.clipboard) return;
  document.querySelectorAll(".command-reference td:nth-child(2) > code").forEach(code => {
    const wrapper = document.createElement("span");
    wrapper.className = "command-value";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "copy-inline";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy " + code.textContent);
    button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(code.textContent); button.textContent = "Copied"; }
      catch { button.textContent = "Select"; }
      setTimeout(() => { button.textContent = "Copy"; }, 1500);
    });
    code.before(wrapper); wrapper.append(code, button);
  });
  document.querySelectorAll(".article pre").forEach(pre => {
    const code = pre.querySelector("code");
    if (!code) return;
    const wrap = document.createElement("div");
    wrap.className = "code-wrap";
    const button = document.createElement("button");
    button.className = "copy";
    button.type = "button";
    button.textContent = "Copy";
    button.setAttribute("aria-label", "Copy code example");
    button.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(code.textContent); button.textContent = "Copied"; button.setAttribute("aria-label", "Command copied"); }
      catch { button.textContent = "Select code"; }
      setTimeout(() => { button.textContent = "Copy"; button.setAttribute("aria-label", "Copy code example"); }, 1500);
    });
    pre.before(wrap); wrap.append(pre, button);
  });
})();
