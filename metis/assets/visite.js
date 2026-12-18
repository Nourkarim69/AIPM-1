/* Marcus : visite guidée. Une bulle avec une icône se pose sur chaque rubrique de l'écran
   (Suivant, Précédent, Passer). Rien à télécharger. Le calque est ajouté à la page (document.body)
   pour passer au-dessus de tout ; il est retiré à la fin ou si le composant disparaît.
   À la fin (ou « Passer »), renvoie le déclencheur « fini » à Streamlit. */

const STYLE_ID = "metis-visite-style";

function poserStyle(c) {
  let s = document.getElementById(STYLE_ID);
  if (!s) { s = document.createElement("style"); s.id = STYLE_ID; document.head.appendChild(s); }
  s.textContent = `
.mv-voile{position:fixed;inset:0;z-index:1000000;pointer-events:auto;background:transparent}
.mv-voile.plein{background:rgba(6,8,14,.62);backdrop-filter:blur(2px)}
.mv-spot{position:fixed;z-index:1000001;border-radius:14px;pointer-events:none;
  box-shadow:0 0 0 9999px rgba(6,8,14,.62),0 0 0 2px ${c.accent},0 0 24px 4px ${c.accent}66;
  transition:all .35s cubic-bezier(.3,.9,.3,1)}
.mv-spot::after{content:"";position:absolute;inset:-6px;border-radius:18px;border:2px solid ${c.accent};
  animation:mv-pouls 1.6s ease-out infinite}
@keyframes mv-pouls{0%{opacity:.8;transform:scale(.98)}100%{opacity:0;transform:scale(1.08)}}
.mv-bulle{position:fixed;z-index:1000002;width:min(360px,calc(100vw - 24px));box-sizing:border-box;
  background:${c.carte};color:${c.texte};border:1px solid ${c.bord};border-radius:18px;padding:16px 16px 14px;
  box-shadow:0 18px 50px rgba(0,0,0,.35);font-family:"Source Sans Pro","Source Sans 3",sans-serif;
  transition:top .35s cubic-bezier(.3,.9,.3,1),left .35s cubic-bezier(.3,.9,.3,1),opacity .2s;
  animation:mv-entre .3s ease-out}
@keyframes mv-entre{from{opacity:0;transform:translateY(8px) scale(.97)}to{opacity:1;transform:none}}
.mv-tete{display:flex;align-items:center;gap:12px;margin-bottom:8px}
.mv-ico{width:44px;height:44px;min-width:44px;border-radius:14px;display:flex;align-items:center;justify-content:center;
  background:${c.grad};color:${c.surAccent};font-family:"Material Symbols Rounded";font-size:26px;
  font-variation-settings:"FILL" 1;line-height:1;box-shadow:0 6px 16px ${c.accent}55}
.mv-titre{font-weight:700;font-size:17px;line-height:1.2}
.mv-num{font-size:12px;color:${c.muted};margin-top:2px}
.mv-texte{font-size:14.5px;line-height:1.5;color:${c.texte};opacity:.92}
.mv-hibou{position:absolute;right:-14px;top:-30px;width:52px;height:52px;animation:mv-flotte 3s ease-in-out infinite;
  filter:drop-shadow(0 6px 10px rgba(0,0,0,.3))}
@keyframes mv-flotte{0%,100%{transform:translateY(0) rotate(-4deg)}50%{transform:translateY(-6px) rotate(4deg)}}
.mv-points{display:flex;gap:5px;margin:12px 0 10px}
.mv-points span{height:6px;width:6px;border-radius:3px;background:${c.bord};transition:all .3s}
.mv-points span.on{width:20px;background:${c.accent}}
.mv-actions{display:flex;align-items:center;gap:8px}
.mv-actions button{font:inherit;font-size:14px;border-radius:10px;padding:7px 14px;cursor:pointer;border:1px solid ${c.bord};
  background:transparent;color:${c.texte}}
.mv-actions button:hover{border-color:${c.accent}}
.mv-actions .mv-passer{border:none;color:${c.muted};padding-left:2px;margin-right:auto}
.mv-actions .mv-passer:hover{color:${c.texte}}
.mv-actions .mv-suivant{background:${c.grad};color:${c.surAccent};border:none;font-weight:600;
  box-shadow:0 4px 14px ${c.accent}55}
.mv-fleche{position:absolute;width:14px;height:14px;background:${c.carte};border:1px solid ${c.bord};transform:rotate(45deg)}
`;
}

function visible(el) {
  if (!el) return false;
  const r = el.getBoundingClientRect();
  const st = getComputedStyle(el);
  return r.width > 4 && r.height > 4 && r.right > 0 && r.left < innerWidth && st.visibility !== "hidden"
    && st.display !== "none";
}

function trouver(sel) {
  if (!sel) return null;
  for (const el of document.querySelectorAll(sel)) if (visible(el)) return el;
  return null;
}

function fermer() {
  const v = window.__metisVisite;
  if (!v) return;
  v.noeuds.forEach((n) => n.remove());
  removeEventListener("resize", v.placer);
  removeEventListener("keydown", v.clavier, true);
  clearInterval(v.minuteur);
  window.__metisVisite = null;
}

let MOTS = {};
const T = (s) => (MOTS[s] ?? s);

export default function (component) {
  const { data, setTriggerValue, parentElement } = component;
  MOTS = (data && data.mots) || {};
  // Le composant n'est plus dans la page (visite finie côté Python) : on retire le calque.
  const nettoyer = () => setTimeout(() => { if (!parentElement || !parentElement.isConnected) fermer(); }, 300);
  const cle = data.tour + JSON.stringify(data.etapes.map((e) => e.titre));
  if (window.__metisVisiteFinie === cle) return nettoyer;   // déjà finie : on ne la relance pas
  if (window.__metisVisite && window.__metisVisite.cle === cle) {
    window.__metisVisite.envoyer = setTriggerValue;     // nouvelle exécution : on garde la visite en cours
    return nettoyer;
  }
  fermer();
  poserStyle(data.couleurs);

  const voile = document.createElement("div"); voile.className = "mv-voile";
  const spot = document.createElement("div"); spot.className = "mv-spot";
  const bulle = document.createElement("div"); bulle.className = "mv-bulle";
  bulle.setAttribute("role", "dialog"); bulle.setAttribute("aria-live", "polite");
  document.body.append(voile, spot, bulle);

  const v = { cle, i: 0, noeuds: [voile, spot, bulle], envoyer: setTriggerValue };
  window.__metisVisite = v;

  // Les étapes dont la rubrique n'est pas à l'écran (barre repliée, page étroite…) sont sautées.
  const etapes = () => data.etapes.filter((e) => !e.sel || trouver(e.sel));

  const terminer = () => { window.__metisVisiteFinie = cle; fermer(); v.envoyer("fini", true); };

  const afficher = () => {
    const liste = etapes();
    if (v.i >= liste.length) return terminer();
    if (v.i < 0) v.i = 0;
    const e = liste[v.i], cible = trouver(e.sel);
    bulle.innerHTML = "";
    const hibou = document.createElement("img"); hibou.className = "mv-hibou"; hibou.src = data.hibou; hibou.alt = "";
    const tete = document.createElement("div"); tete.className = "mv-tete";
    const ico = document.createElement("div"); ico.className = "mv-ico"; ico.textContent = e.icone || "info";
    const bloc = document.createElement("div");
    const titre = document.createElement("div"); titre.className = "mv-titre"; titre.textContent = e.titre;
    const num = document.createElement("div"); num.className = "mv-num"; num.textContent = `Étape ${v.i + 1} sur ${liste.length}`;
    bloc.append(titre, num); tete.append(ico, bloc);
    const texte = document.createElement("div"); texte.className = "mv-texte"; texte.textContent = e.texte;
    const points = document.createElement("div"); points.className = "mv-points";
    liste.forEach((_, k) => { const p = document.createElement("span"); if (k === v.i) p.className = "on"; points.appendChild(p); });
    const actions = document.createElement("div"); actions.className = "mv-actions";
    const passer = document.createElement("button"); passer.className = "mv-passer"; passer.textContent = T("Passer");
    passer.onclick = terminer;
    actions.appendChild(passer);
    if (v.i > 0) {
      const prec = document.createElement("button"); prec.textContent = T("Précédent");
      prec.onclick = () => { v.i -= 1; afficher(); };
      actions.appendChild(prec);
    }
    const suiv = document.createElement("button"); suiv.className = "mv-suivant";
    suiv.textContent = v.i === liste.length - 1 ? T("C'est parti !") : T("Suivant");
    suiv.onclick = () => { v.i += 1; afficher(); };
    actions.appendChild(suiv);
    const fleche = document.createElement("div"); fleche.className = "mv-fleche";
    bulle.append(fleche, hibou, tete, texte, points, actions);
    v.cible = cible; v.fleche = fleche;
    if (cible) {
      voile.classList.remove("plein");
      cible.scrollIntoView({ block: "center", behavior: "smooth" });
      setTimeout(v.placer, 380);
    } else {
      voile.classList.add("plein");
    }
    v.placer();
    suiv.focus({ preventScroll: true });
  };

  v.placer = () => {
    const b = bulle.getBoundingClientRect(), m = 12;
    if (!v.cible || !v.cible.isConnected) {
      spot.style.opacity = "0";
      if (v.fleche) v.fleche.style.display = "none";
      bulle.style.left = Math.max(m, (innerWidth - b.width) / 2) + "px";
      bulle.style.top = Math.max(m, (innerHeight - b.height) / 2) + "px";
      return;
    }
    const r = v.cible.getBoundingClientRect(), pad = 6;
    spot.style.opacity = "1";
    Object.assign(spot.style, { left: r.left - pad + "px", top: r.top - pad + "px",
                                width: r.width + 2 * pad + "px", height: r.height + 2 * pad + "px" });
    // Sous la rubrique si la place le permet, sinon au-dessus, sinon à côté.
    let top, left, cote;
    if (r.bottom + pad + 14 + b.height < innerHeight - m) { top = r.bottom + pad + 14; cote = "haut"; }
    else if (r.top - pad - 14 - b.height > m) { top = r.top - pad - 14 - b.height; cote = "bas"; }
    else { top = Math.min(Math.max(m, r.top), innerHeight - b.height - m); cote = "gauche"; }
    if (cote === "gauche") {
      left = r.right + pad + 14;
      if (left + b.width > innerWidth - m) { left = r.left - pad - 14 - b.width; cote = "droite"; }
    } else {
      left = r.left + r.width / 2 - b.width / 2;
    }
    left = Math.min(Math.max(m, left), innerWidth - b.width - m);
    bulle.style.left = left + "px"; bulle.style.top = top + "px";
    const f = v.fleche.style; f.display = "block"; f.top = f.left = f.right = f.bottom = "";
    const cx = Math.min(Math.max(18, r.left + r.width / 2 - left - 7), b.width - 32);
    const cy = Math.min(Math.max(18, r.top + r.height / 2 - top - 7), b.height - 32);
    if (cote === "haut") { f.top = "-8px"; f.left = cx + "px"; f.borderRight = f.borderBottom = "none"; f.borderLeft = f.borderTop = ""; }
    else if (cote === "bas") { f.bottom = "-8px"; f.left = cx + "px"; f.borderLeft = f.borderTop = "none"; f.borderRight = f.borderBottom = ""; }
    else if (cote === "gauche") { f.left = "-8px"; f.top = cy + "px"; f.borderRight = f.borderTop = "none"; f.borderLeft = f.borderBottom = ""; }
    else { f.right = "-8px"; f.top = cy + "px"; f.borderLeft = f.borderBottom = "none"; f.borderRight = f.borderTop = ""; }
  };

  v.clavier = (ev) => {
    if (!window.__metisVisite) return;
    if (ev.key === "Escape") { ev.preventDefault(); ev.stopPropagation(); terminer(); }
    else if (ev.key === "ArrowRight") { ev.preventDefault(); v.i += 1; afficher(); }
    else if (ev.key === "ArrowLeft" && v.i > 0) { ev.preventDefault(); v.i -= 1; afficher(); }
  };
  addEventListener("resize", v.placer);
  addEventListener("keydown", v.clavier, true);
  // La page peut bouger (Streamlit redessine) : on recale la bulle régulièrement.
  v.minuteur = setInterval(() => { if (v.cible && !v.cible.isConnected) v.cible = trouver(etapes()[v.i]?.sel); v.placer(); }, 500);
  voile.addEventListener("click", (ev) => ev.stopPropagation());

  // Barre de gauche repliée : on l'ouvre pour pouvoir montrer ses rubriques.
  const ouvrir = document.querySelector('[data-testid="stExpandSidebarButton"] button, [data-testid="stExpandSidebarButton"]');
  if (ouvrir && !trouver('[data-testid="stSidebarUserContent"]')) ouvrir.click();
  setTimeout(afficher, ouvrir ? 600 : 250);
  return nettoyer;
}
