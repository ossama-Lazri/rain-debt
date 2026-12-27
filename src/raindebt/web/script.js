"use strict";
{
  const $ = (selector) => document.querySelector(selector);
  const all = (selector) => [...document.querySelectorAll(selector)];
  const data = JSON.parse($("#data").textContent);
  const announce = (text) => { $("#status").textContent = text; };

  // Une seule zone, commune au graphique, au choix, au panneau et à l'historique.
  let current = data.start;

  const inAddress = () => {
    // Les anciens liens commencent par #area=.
    const match = /^#(?:zone|area)=(.+)$/.exec(location.hash);
    return match && data.areas.includes(match[1]) ? match[1] : null;
  };

  function show(area) {
    current = area;
    const chosen = inAddress() !== null;
    for (const link of all("[data-area]")) {
      const marked = chosen || !link.closest(".wells");
      if (marked && link.dataset.area === area) link.setAttribute("aria-current", "true");
      else link.removeAttribute("aria-current");
    }
    for (const item of all("[data-panel], [data-row]")) {
      item.classList.toggle("on", (item.dataset.panel ?? item.dataset.row) === area);
    }
    $("#history-area").value = area;
  }

  function choose(area) {
    if (area !== current || !inAddress()) history.pushState({ area }, "", `#zone=${area}`);
    show(area);
    announce($(".panel.on .summary").textContent);
  }

  for (const link of all("[data-area]")) {
    link.addEventListener("click", (event) => {
      if (event.ctrlKey || event.metaKey || event.shiftKey) return;
      event.preventDefault();
      choose(link.dataset.area);
      if (link.closest(".wells")) {
        $("#zones").scrollIntoView();
        $(".panel.on h3").focus({ preventScroll: true });
      }
    });
  }
  $("#history-area").addEventListener("change", (event) => choose(event.target.value));

  // Chaque étape de navigation garde sa zone, même après un lien vers une rubrique.
  addEventListener("popstate", (event) => {
    const area = inAddress() ?? event.state?.area;
    if (area) show(area);
    else history.replaceState({ area: current }, "");
  });
  show(inAddress() ?? data.start);
  history.replaceState({ area: current }, "");
  if (inAddress()) $("#zones").scrollIntoView();

  // Remboursement : seules les quatre durées calculées existent.
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const list = $(".odds");
  function setPeriod(years) {
    const { title, rows } = data.odds[years];
    const items = new Map(all(".odds li").map((item) => [item.dataset.odds, item]));
    const before = new Map([...items].map(([area, item]) => [area, item.offsetTop]));
    for (const [area, share, text] of rows) {
      const item = items.get(area);
      item.querySelector("i").style.setProperty("--s", share);
      item.querySelector("b").textContent = text;
      list.append(item);
    }
    $("#odds-title").textContent = title;
    if (still.matches) return;
    for (const [area, item] of items) {
      const shift = before.get(area) - item.offsetTop;
      if (shift) {
        item.animate([{ transform: `translateY(${shift}px)` }, { transform: "none" }],
          { duration: 250, easing: "ease-out" });
      }
    }
  }
  for (const input of all("[name=period]")) {
    input.addEventListener("change", () => {
      setPeriod(input.value);
      announce($("#odds-title").textContent);
    });
    if (input.checked && !input.defaultChecked) setPeriod(input.value);
  }

  // Grille : un seul arrêt avec Tab, puis les flèches.
  const heat = $(".heat");
  const grid = all(".heat tbody tr").map((row) => [...row.querySelectorAll("td")]);
  const seasons = all(".heat thead tr:last-child th").slice(1).map((cell) => cell.textContent);
  heat.setAttribute("role", "grid");
  let active = grid[0][grid[0].length - 1];
  active.tabIndex = 0;

  function read(cell) {
    const name = cell.parentElement.querySelector("th").textContent;
    const words = data.words[cell.className];
    $(".readout").textContent =
      `${name}, ${seasons[cell.cellIndex - 1]}\u00a0: ${words ? `indice ${cell.textContent} (${words})` : "données manquantes"}`;
  }
  const cellOf = (event) => event.target.closest(".heat td");
  heat.addEventListener("pointerover", (event) => cellOf(event) && read(cellOf(event)));
  heat.addEventListener("click", (event) => cellOf(event)?.focus());
  heat.addEventListener("focusin", (event) => {
    const cell = cellOf(event);
    if (!cell) return;
    active.tabIndex = -1;
    cell.tabIndex = 0;
    active = cell;
    read(cell);
  });
  for (const cell of grid.flat()) if (cell !== active) cell.tabIndex = -1;
  heat.addEventListener("keydown", (event) => {
    const row = grid.findIndex((cells) => cells.includes(active));
    const column = grid[row].indexOf(active);
    const last = grid[row].length - 1;
    const target = {
      ArrowLeft: [row, column - 1], ArrowRight: [row, column + 1],
      ArrowUp: [row - 1, column], ArrowDown: [row + 1, column],
      Home: [row, 0], End: [row, last],
    }[event.key];
    if (!target) return;
    event.preventDefault();
    grid[target[0]]?.[target[1]]?.focus();
  });

  // Tri du tableau ; les valeurs manquantes restent toujours à la fin.
  const body = $(".results tbody");
  const heads = all(".results thead th");
  heads.forEach((head, index) => {
    const button = head.querySelector("button");
    button.disabled = false;
    button.addEventListener("click", () => {
      const first = index ? "descending" : "ascending";
      const other = index ? "ascending" : "descending";
      const order = head.getAttribute("aria-sort") === first ? other : first;
      heads.forEach((item) => item.removeAttribute("aria-sort"));
      head.setAttribute("aria-sort", order);
      const sign = order === "ascending" ? 1 : -1;
      const key = (row) => row.cells[index].dataset.v;
      const compare = (a, b) => (index ? a - b : a.localeCompare(b, "fr"));
      const rows = [...body.rows].sort((a, b) => {
        const [x, y] = [key(a), key(b)];
        if (x === undefined || y === undefined) return (x === undefined) - (y === undefined);
        return sign * compare(x, y);
      });
      body.append(...rows);
      const words = { ascending: "croissant", descending: "décroissant" }[order];
      announce(`Tableau trié par «\u00a0${button.textContent}\u00a0», ordre ${words}`);
    });
  });

  addEventListener("beforeprint", () => all("details").forEach((item) => { item.open = true; }));
}
