(() => {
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
  if (!navigator.clipboard) return;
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
