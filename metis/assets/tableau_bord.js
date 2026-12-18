/* Marcus : tableau de bord du projet. Porté d'AIPM-ECE (frontend/components/Dashboard.jsx et Charts.jsx :
   CountUp, Spark, AreaChart, Ring, Bars, HBars, fil d'activité, indicateur « en direct »), réécrit
   sans React pour les composants Streamlit v2. Tout le texte venant du projet est inséré en texte
   (textContent), jamais en HTML. Déclencheurs renvoyés à Streamlit : « aller » (page), « actualiser ». */

const SVG = "http://www.w3.org/2000/svg";
const reduit = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// Langue : data.mots donne la traduction des textes écrits ici, data.langue la langue des dates.
let MOTS = {}, LOCALE = "fr-FR";
const T = (s) => (MOTS[s] ?? s);

function h(tag, attrs = {}, enfants = []) {
  const svg = ["svg", "path", "circle", "line", "text", "g", "rect", "defs", "linearGradient", "stop"].includes(tag);
  const el = svg ? document.createElementNS(SVG, tag) : document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null || v === false) continue;
    if (k === "texte") el.textContent = T(v);
    else if (k === "title" || k === "aria-label") el.setAttribute(k, T(v));
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on")) el.addEventListener(k.slice(2), v);
    else el.setAttribute(k, v);
  }
  for (const e of [].concat(enfants)) if (e) el.appendChild(e);
  return el;
}

const nombre = (v, dec = 0) => Number(v).toLocaleString(LOCALE, { minimumFractionDigits: dec, maximumFractionDigits: dec });

// Nombre qui défile jusqu'à sa valeur (CountUp)
function compter(el, valeur, suffixe = "", dec = 0) {
  if (valeur == null) { el.textContent = "—"; return; }
  if (reduit()) { el.textContent = nombre(valeur, dec) + suffixe; return; }
  const debut = performance.now(), duree = 900;
  const pas = (t) => {
    if (!el.isConnected && t - debut > 50) return;
    const k = Math.min(1, (t - debut) / duree), e = 1 - Math.pow(1 - k, 3);
    el.textContent = nombre(valeur * e, dec) + suffixe;
    if (k < 1) requestAnimationFrame(pas);
  };
  requestAnimationFrame(pas);
}

function spark(valeurs) {
  if (!valeurs?.length || !valeurs.some((v) => v)) return null;
  const W = 96, H = 28, max = Math.max(1, ...valeurs);
  const d = valeurs.map((v, i) => `${i ? "L" : "M"}${((i * W) / Math.max(1, valeurs.length - 1)).toFixed(1)},${(H - 2 - (v * (H - 4)) / max).toFixed(1)}`).join("");
  return h("svg", { class: "spark", viewBox: `0 0 ${W} ${H}`, "aria-hidden": "true" }, h("path", { d, pathLength: "1", class: "draw" }));
}

function kpi(k, aller) {
  const b = h("b");
  const el = h(k.aller ? "button" : "div", { class: `kpi ${k.tone || ""} ${k.aller ? "click" : ""}`,
    title: k.aller ? "Ouvrir" : null, onclick: k.aller ? () => aller(k.aller) : null },
    [h("small", { texte: k.label }), b, h("span", { class: "ksub", texte: k.sub }), spark(k.spark)]);
  compter(b, k.value, k.suffix || "", k.value % 1 ? 1 : 0);
  return el;
}

// Courbe aire : actions par jour, réponses des agents en second trait (AreaChart)
function courbe(data) {
  const W = 640, H = 200, P = { l: 28, r: 10, t: 14, b: 24 };
  const max = Math.max(4, ...data.map((d) => d.actions));
  const x = (i) => P.l + (i * (W - P.l - P.r)) / Math.max(1, data.length - 1);
  const y = (v) => H - P.b - (v * (H - P.t - P.b)) / max;
  const chemin = (k) => data.map((d, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(d[k]).toFixed(1)}`).join("");
  const aire = `${chemin("actions")}L${x(data.length - 1)},${H - P.b}L${x(0)},${H - P.b}Z`;
  const fmt = (j) => new Date(j + "T12:00").toLocaleDateString(LOCALE, { day: "numeric", month: "short" });
  const gid = "tbgrad" + Math.random().toString(36).slice(2, 8);
  const svg = h("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Activité par jour sur 14 jours" }, [
    h("defs", {}, h("linearGradient", { id: gid, x1: "0", x2: "0", y1: "0", y2: "1" }, [
      h("stop", { offset: "0", "stop-color": "var(--acc)", "stop-opacity": ".35" }),
      h("stop", { offset: "1", "stop-color": "var(--acc)", "stop-opacity": "0" })])),
  ]);
  for (const t of [0, Math.round(max / 2), max]) {
    svg.append(h("line", { x1: P.l, x2: W - P.r, y1: y(t), y2: y(t), class: "gl" }),
      h("text", { x: P.l - 8, y: y(t) + 4, class: "axis", "text-anchor": "end", texte: String(t) }));
  }
  svg.append(h("path", { d: aire, fill: `url(#${gid})`, class: "area-fill" }),
    h("path", { d: chemin("actions"), class: "line draw", pathLength: "1" }),
    h("path", { d: chemin("reponses"), class: "line second draw", pathLength: "1" }));
  const curseur = h("g");
  const boite = h("div", { class: "chart" });
  const bulle = h("div", { class: "tip", style: { display: "none" } });
  data.forEach((d, i) => {
    if (i % 2 === (data.length - 1) % 2) svg.append(h("text", { x: x(i), y: H - 6, class: "axis", "text-anchor": "middle", texte: fmt(d.jour) }));
    svg.append(h("rect", { x: x(i) - 18, y: 0, width: 36, height: H, fill: "transparent", onmouseenter: () => {
      curseur.replaceChildren(h("line", { x1: x(i), x2: x(i), y1: P.t, y2: H - P.b, class: "cursor" }),
        h("circle", { cx: x(i), cy: y(d.actions), r: "5", class: "dot" }));
      bulle.replaceChildren(h("b", { texte: fmt(d.jour) }), document.createTextNode(`${d.actions} ${T("action(s)")} · ${d.reponses} ${T("réponse(s) d'agent")}`));
      bulle.style.left = `${(x(i) / W) * 100}%`; bulle.style.display = "block";
    } }));
  });
  if (data.length) svg.append(h("circle", { cx: x(data.length - 1), cy: y(data[data.length - 1].actions), r: "4.5", class: "dot pulse-dot" }));
  svg.append(curseur);
  boite.addEventListener("mouseleave", () => { curseur.replaceChildren(); bulle.style.display = "none"; });
  boite.append(svg, bulle, h("div", { class: "legend" }, [
    h("span", {}, [h("i", { class: "sw acc" }), document.createTextNode(T("Actions (équipe, Gantt, risques, Jira)"))]),
    h("span", {}, [h("i", { class: "sw ok" }), document.createTextNode(T("Réponses des agents"))])]));
  return boite;
}

// Anneau de progression 0–100 (Ring)
function anneau(a, taille = 112) {
  const r = 46, c = 2 * Math.PI * r, v = a.value == null ? 0 : Math.max(0, Math.min(100, a.value));
  const val = h("circle", { cx: "55", cy: "55", r, class: `val ${a.tone || ""}`, "stroke-dasharray": c, "stroke-dashoffset": c, transform: "rotate(-90 55 55)" });
  const b = h("b");
  const el = h("div", { class: "ring", style: { width: taille + "px" } }, [
    h("svg", { viewBox: "0 0 110 110", width: taille, height: taille, role: "img",
      "aria-label": `${a.label} : ${a.value == null ? T("aucune donnée") : a.value + " %"}` }, [h("circle", { cx: "55", cy: "55", r, class: "track" }), val]),
    h("div", { class: "ring-in" }, [b, h("small", { texte: a.label })])]);
  requestAnimationFrame(() => requestAnimationFrame(() => val.setAttribute("stroke-dashoffset", c * (1 - v / 100))));
  compter(b, a.value, a.value == null ? "" : " %", a.value != null && a.value % 1 ? 1 : 0);
  return el;
}

// Barres verticales : aujourd'hui heure par heure (Bars)
function barres(valeurs, actuelle) {
  const max = Math.max(1, ...valeurs);
  return h("div", { class: "bars", style: { height: "120px" }, role: "img", "aria-label": "Activité par heure" },
    valeurs.map((v, i) => h("div", { class: `bcol ${i === actuelle ? "now" : ""}`, title: `${i}h : ${v}` }, [
      h("span", { style: { height: `${(v / max) * 100}%`, animationDelay: `${i * 18}ms` } }),
      i % 3 === 0 ? h("small", { texte: `${i}h` }) : null])));
}

// Barres horizontales (HBars)
function hbarres(items, vide) {
  if (!items.length) return h("p", { class: "note", texte: vide });
  const max = Math.max(1, ...items.map((i) => i.value));
  return h("ul", { class: "hbars" }, items.map((it, k) => h("li", {}, [
    h("span", { class: "hl", texte: it.label, title: it.label }),
    h("span", { class: "ht" }, h("i", { style: { width: `${(it.value / max) * 100}%`, animationDelay: `${k * 60}ms` } })),
    h("b", { texte: String(it.value) })])));
}

const ilya = (iso) => {
  const s = Math.max(0, (Date.now() - new Date(iso)) / 1000);
  return s < 60 ? T("à l'instant") : s < 3600 ? T("il y a {} min").replace("{}", Math.round(s / 60)) : s < 86400 ? T("il y a {} h").replace("{}", Math.round(s / 3600))
    : new Date(iso).toLocaleDateString(LOCALE);
};

function panneau(titre, contenu, note, classe = "") {
  return h("section", { class: `panel ${classe}` }, [
    h("div", { class: "ph" }, [h("h3", { texte: titre }), note ? h("span", { class: "note", texte: note }) : null]), contenu]);
}

export default function (component) {
  const { data, parentElement, setTriggerValue } = component;
  if (!data) return;
  MOTS = data.mots || {}; LOCALE = data.langue === "en" ? "en-GB" : "fr-FR";
  const cle = JSON.stringify(data);
  let racine = parentElement.querySelector(".tb");
  if (racine && racine.dataset.cle === cle) return;        // mêmes chiffres : on ne rejoue pas les animations
  if (!racine) { racine = h("div", { class: "tb" }); parentElement.appendChild(racine); }
  racine.dataset.cle = cle;
  const aller = (page) => setTriggerValue("aller", page);

  const fil = data.fil.length ? h("ul", { class: "feed" }, data.fil.map((a, k) => h("li", { class: a.alerte ? "alerte" : "", style: { animationDelay: `${k * 40}ms` } }, [
    h("i", { class: "fdot", "aria-hidden": "true" }),
    h("div", { class: "ft" }, [h("span", { texte: a.quoi }), h("small", { texte: `${a.qui} · ${ilya(a.quand)}` })]),
    h("span", { class: "badge", texte: a.qui })]))) : h("p", { class: "note", texte: "Rien pour l'instant : lance l'équipe au bureau." });

  racine.replaceChildren(
    h("div", { class: "tete" }, h("button", { class: "live", title: "Actualiser maintenant", onclick: () => setTriggerValue("actualiser", Date.now()) },
      [h("i", { "aria-hidden": "true" }), document.createTextNode(T("En direct · mis à jour à {}").replace("{}", data.maj))])),
    h("div", { class: "kpis" }, data.kpis.map((k) => kpi(k, aller))),
    h("div", { class: "grille" }, [
      panneau("Activité des 14 derniers jours", courbe(data.serie), "Survole pour le détail"),
      panneau("Santé du projet", h("div", { class: "ring-row" }, data.anneaux.map((a) => anneau(a))), null, "rings")]),
    h("div", { class: "grille3" }, [
      panneau("Aujourd'hui, heure par heure", barres(data.par_heure, data.heure)),
      panneau("Qui a travaillé (7 j)", hbarres(data.qui, "Personne cette semaine.")),
      panneau("Risques par catégorie", hbarres(data.categories, "Aucun risque au registre."))]),
    panneau("Dernières actions", fil, "Journal du projet"));
}
