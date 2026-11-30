// ===================================================================== yardımcılar
const $ = (s) => document.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const post = (url, body) => fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
  .then(async (r) => { if (!r.ok) throw new Error(`${r.status} ${(await r.text()).slice(0, 120)}`); return r.json(); });
const saat = () => new Date().toLocaleTimeString("tr-TR", { hour: "2-digit", minute: "2-digit" });
const li = (xs) => (xs || []).map((x) => `<li>${esc(x)}</li>`).join("");

function toast(baslik, metin, tip = "ok", ms = 6500) {
  const t = document.createElement("div");
  t.className = `toast ${tip}`; t.innerHTML = `<b>${esc(baslik)}</b><span>${esc(metin)}</span>`;
  $("#toasts").appendChild(t);
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 300); }, ms);
}

// düğüm/kenar görünümü (bej tema; graf gezgini + mini graf ortak)
// her renk beyaz etiketle ≥ 4.5:1 kontrast verecek koyulukta seçildi
const RENK = {
  madde: "#612634", ek: "#7a4652", gecici: "#635655", bolum: "#77533e", konu: "#4d6048",
  dava: "#84383f", dava_turu: "#755142", dis_madde: "#65526a", kanun: "#57554b",
};
const TUR_AD = {
  madde: "Madde", ek: "Ek madde", gecici: "Geçici madde", bolum: "Bölüm", konu: "Konu",
  dava: "Dava", dava_turu: "Dava türü", dis_madde: "Dış madde", kanun: "Değiştiren kanun",
};
const KENAR = {
  ATIF: "#803a4a", YAPTIRIM: "#943b36", KONU: "#536648", BOLUMDE: "#947451", SONRAKI: "#b4a99b",
  DEGISTIREN: "#a2968a", DAVA_ATIF: "#8b354b", DAVA_DIS_ATIF: "#6a526b", TURU: "#8c5945", DAVA_KANUN: "#8b354b",
};
const KENAR_AD = {
  ATIF: "atıf yapar", YAPTIRIM: "yaptırımı", KONU: "konusu", BOLUMDE: "bölümünde", SONRAKI: "sonraki madde",
  DEGISTIREN: "değiştirdi", DAVA_ATIF: "dava atfı", DAVA_DIS_ATIF: "dış atıf", TURU: "türü", DAVA_KANUN: "kanun atfı",
};
const SEKIL = { bolum: "hexagon", konu: "diamond", dava: "square", dava_turu: "triangle" };
const madMi = (id) => /^(M|EK|GEC)\d+$/.test(id), davaMi = (id) => /^D\d+$/.test(id);

function visNode(n, o = {}) {
  const c = RENK[n.tur] || "#888";
  const boy = { bolum: 24, konu: 20, dava: 15, dava_turu: 13 }[n.tur] || 11;
  return {
    id: n.id, label: o.label ?? n.label, title: n.ad || n.label, shape: SEKIL[n.tur] || "dot",
    size: o.vurgu ? boy + 6 : boy, borderWidth: o.vurgu || o.acik ? 3 : 1.5,
    color: { background: c, border: o.vurgu ? "#ac666b" : "#ffffff",
             highlight: { background: c, border: "#332825" }, hover: { background: c, border: "#332825" } },
    font: { color: "#332825", size: n.tur === "bolum" || n.tur === "konu" ? 13 : 12, face: "Source Sans 3",
            strokeWidth: 4, strokeColor: "#ffffff" },
    shadow: { enabled: true, color: "rgba(21,32,51,.15)", size: 6, x: 0, y: 2 }, _tur: n.tur,
  };
}
function visEdge(e) {
  const kalin = ["ATIF", "YAPTIRIM", "DAVA_ATIF", "DAVA_DIS_ATIF"].includes(e.tur);
  return {
    id: `${e.from}>${e.to}>${e.tur}`, from: e.from, to: e.to, _tur: e.tur, title: KENAR_AD[e.tur] || e.tur,
    color: { color: KENAR[e.tur] || "#999", opacity: kalin ? 0.85 : 0.5, highlight: "#332825", hover: "#332825" },
    width: kalin ? 1.8 : 1, arrows: { to: { enabled: kalin, scaleFactor: 0.5 } },
    dashes: e.tur === "YAPTIRIM", smooth: { type: "continuous" },
  };
}

// ===================================================================== sekmeler
document.querySelectorAll(".tab").forEach((t) => t.onclick = () => {
  document.querySelectorAll(".tab").forEach((x) => x.classList.toggle("active", x === t));
  document.querySelectorAll(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + t.dataset.view));
  if (t.dataset.view === "graf") grafYukle();
  if (t.dataset.view === "egitmen") { $("#eg-pip").hidden = true; egitmenCiz(); }
});

// ===================================================================== oturum durumu
// Avukat masası ve eğitmen paneli aynı oturum nesnesini okur; eğitmen paneli onun "ayna"sıdır.
const S = {
  vaka: null, ad: "Müvekkil", dosya: null,        // dosya: {profil, anahtar, karar}
  gecmis: [],                                     // DeepSeek'e giden mesajlar (user=avukat)
  kayit: [],                                      // ayna: {rol, metin, etiket, olgular, adimlar}
  bulunan: new Map(), atilan: new Map(),          // id -> {..., tur, saat}
  zaman: [], tur: 0, sonuc: null, baslangic: null,
  dayanak: new Map(),                             // avukatın işaretlediği maddeler: id -> {id, baslik}
};
// görüşme süresi (eğitmen raporunda)
setInterval(() => {
  if (!S.baslangic) return;
  const dk = Math.floor((Date.now() - S.baslangic) / 60000), sn = Math.floor((Date.now() - S.baslangic) / 1000) % 60;
  $("#eg-sure").textContent = `süre ${dk}:${String(sn).padStart(2, "0")}`;
}, 1000);
function olay(tip, metin) {
  S.zaman.push({ tip, metin, saat: saat() });
  if (!$("#view-egitmen").classList.contains("active")) $("#eg-pip").hidden = false;
  egitmenCiz();
}
function olgulariIsle(list, kanit = {}) {
  // kanit: olguyu ortaya çıkaran {soru, cevap}; eğitmen raporunda alıntı olarak gösterilir
  list.forEach((k) => {
    if (S.bulunan.has(k.id)) return;
    S.bulunan.set(k.id, { ...k, tur: S.tur, saat: saat(), ...kanit });
    toast("Kritik olgu yakalandı", k.olgu, "ok");
    olay("olgu", `${k.id} · ${k.olgu}`);
  });
  sayacGuncelle();
}
function adimlariIsle(list) {
  list.forEach((a) => {
    if (S.atilan.has(a.id)) return;
    S.atilan.set(a.id, { ...a, tur: S.tur, saat: saat() });
    olay("adim", `${a.id} · ${a.adim}`);
  });
}
function sayacGuncelle() {
  const top = S.dosya?.anahtar?.kritik_olgular?.length || 0;
  $("#olgu-chip").hidden = !S.vaka;
  $("#olgu-say").textContent = `${S.bulunan.size}/${top}`;
}
function aramaKaydet(eylem) {
  if (!S.vaka || $("#view-egitmen").classList.contains("active")) return;   // eğitmenin tıklamaları sayılmaz
  S.kayit.push({ rol: "sys", metin: eylem });
  olay("arama", eylem);
  post("/api/vaka/eylem", { vaka: S.vaka, eylem, atilan: [...S.atilan.keys()] })
    .then((r) => adimlariIsle(r.adimlar)).catch(() => {});
}

// ===================================================================== çekmece (detay)
const drawer = $("#drawer");
$("#drawer-x").onclick = () => drawer.classList.remove("open");
async function maddeAc(id) {
  const m = await fetch(`/api/madde/${id}`).then((r) => r.json());
  aramaKaydet(`Madde metnini okudu: ${m.baslik_tam}`);
  $("#drawer-body").innerHTML = `<span class="tag">${esc(m.bolum || "4857 sayılı İş Kanunu")}</span>
    <h2>${esc(m.baslik_tam)} ${m.mulga ? '<span class="badge b-mulga">MÜLGA</span>' : ""}</h2>
    <pre>${esc(m.metin)}</pre>
    ${m.atiflar?.length ? `<p class="m">Atıf yapılan maddeler · ${m.atiflar.map((a) => `<button type="button" class="cite" data-m="${a.hedef}">${a.hedef}</button>`).join(" ")}</p>` : ""}`;
  drawer.classList.add("open");
}
async function davaAc(id) {
  const d = await fetch(`/api/dava/${id}`).then((r) => r.json());
  aramaKaydet(`Emsal kararı okudu: ${d.id} · ${d.dava_turu}`);
  $("#drawer-body").innerHTML = `<span class="badge ${d.karar_yonu === "KABUL" ? "b-kabul" : "b-ret"}">${d.karar_yonu}</span>
    <h2>${esc(d.id)} · ${esc(d.dava_turu)}</h2>
    <p class="m">${esc(d.sehir)} · ${esc(d.karar_tarihi)} · ${d.maddeler.map(esc).join(", ")}</p>
    <div class="card"><b>Özet.</b> ${esc(d.ozet)}</div><pre>${esc(d.metin)}</pre>`;
  drawer.classList.add("open");
}
document.addEventListener("click", (e) => {
  const p = e.target.closest("[data-pick],[data-unpick]");
  if (p) { e.stopPropagation(); dayanakToggle(p.dataset.pick || p.dataset.unpick, p.dataset.baslik); return; }
  const c = e.target.closest("[data-m],[data-d]");
  if (!c || c.closest(".graf-canvas")) return;
  c.dataset.m ? maddeAc(c.dataset.m) : davaAc(c.dataset.d);
});

// ===================================================================== EMSAL ARAMA (sol)
const davaFiltre = () => ({
  dava_turu: $("#f-tur").value, karar_yonu: $("#f-yon").value, sehir: $("#f-sehir").value,
  yil: $("#f-yil").value, madde: $("#f-madde").value.trim(),
});
function davaKart(d) {
  return `<article class="item" data-d="${d.id}">
    <div class="doc-meta"><span class="doc-id"><svg class="icon" aria-hidden="true"><use href="#i-file"/></svg>Dosya ${esc(d.id)}</span>
      <span class="badge ${d.karar_yonu === "KABUL" ? "b-kabul" : "b-ret"}">${esc(d.karar_yonu)}</span></div>
    <button type="button" class="doc-open">${esc(d.dava_turu)}</button>
    <div class="m">${esc(d.sehir)} · ${esc(d.tarih)}${d.skor != null ? ` · benzerlik ${d.skor}` : ""}</div>
    <div class="o">${esc(d.ozet)}</div></article>`;
}
let davaSira = 0;
async function davaAra(e) {
  e?.preventDefault();
  const q = $("#dava-q").value.trim(), benim = ++davaSira;
  $("#dava-meta").className = "list-meta";
  $("#dava-meta").textContent = q ? "Aranıyor…" : "";
  $("#dava-list").innerHTML = '<div class="skeleton"></div>'.repeat(3);
  try {
    const r = await post("/api/dava", { q, filtre: davaFiltre(), haric: S.vaka?.dava_id });
    if (benim !== davaSira) return;                 // eski isteğin cevabı yenisini ezmesin
    $("#dava-meta").textContent = `${r.davalar.length} karar${q ? ` · “${q}”` : ""}`;
    $("#dava-list").innerHTML = r.davalar.length ? r.davalar.map(davaKart).join("") : '<div class="empty">Sonuç bulunamadı</div>';
    if (q) aramaKaydet(`Emsal araması: “${q}”`);
  } catch (err) {
    $("#dava-meta").className = "list-meta err"; $("#dava-meta").textContent = "Arama başarısız: " + err.message;
    $("#dava-list").innerHTML = "";
  }
}
$("#dava-form").addEventListener("submit", davaAra);
["#f-tur", "#f-yon", "#f-sehir", "#f-yil"].forEach((s) => $(s).addEventListener("change", () => davaAra()));

fetch("/api/dava/facets").then((r) => r.json()).then((f) => {
  const doldur = (sel, xs) => $(sel).insertAdjacentHTML("beforeend", xs.map((x) => `<option>${esc(x)}</option>`).join(""));
  doldur("#f-tur", f.dava_turu); doldur("#f-yon", f.karar_yonu); doldur("#f-sehir", f.sehir); doldur("#f-yil", f.yil);
  davaAra();
});

// ===================================================================== MEVZUAT (sağ)
let mevMod = "graph";
document.querySelectorAll("#mev-mod button").forEach((b) => b.onclick = () => {
  mevMod = b.dataset.v;
  document.querySelectorAll("#mev-mod button").forEach((x) => x.classList.toggle("on", x === b));
});
function miniGraf(g) {
  const el = $("#mini-graph"); el.innerHTML = "";
  if (!g.nodes.length) { el.innerHTML = '<div class="empty">Alt graf boş</div>'; return; }
  const net = new vis.Network(el, {
    nodes: new vis.DataSet(g.nodes.map((n) => visNode(n, { vurgu: n.secili }))),
    edges: new vis.DataSet(g.edges.map(visEdge)),
  }, {
    physics: { solver: "forceAtlas2Based", forceAtlas2Based: { gravitationalConstant: -45, springLength: 70 }, stabilization: { iterations: 150 } },
    interaction: { hover: true, tooltipDelay: 120, keyboard: false },
  });
  net.on("click", (p) => { const id = p.nodes[0]; if (id && madMi(id)) maddeAc(id); });
}
// ---- dayanak seçimi: yalnızca işaretlenen maddeler çözüme/değerlendirmeye gider
function dayanakToggle(id, baslik) {
  if (S.dayanak.has(id)) S.dayanak.delete(id);
  else {
    S.dayanak.set(id, { id, baslik: baslik || id });
    if (S.vaka) olay("arama", `Dayanak eklendi · ${baslik || id}`);
  }
  dayanakCiz();
}
function dayanakCiz() {
  document.querySelectorAll("[data-pick]").forEach((b) => {
    const on = S.dayanak.has(b.dataset.pick);
    b.classList.toggle("on", on); b.setAttribute("aria-pressed", on);
    b.title = on ? "Dayanaklardan çıkar" : "Dayanak olarak işaretle";
    b.closest(".item")?.classList.toggle("secili", on);
  });
  const ch = [...S.dayanak.values()].map((d) =>
    `<span class="chip">${esc(d.baslik)}<button type="button" data-unpick="${d.id}" aria-label="Çıkar">×</button></span>`).join("");
  const bar = $("#dayanak-bar");
  bar.hidden = !S.dayanak.size;
  bar.innerHTML = `<div class="lbl">Dayanaklarım · ${S.dayanak.size}</div><div class="chips">${ch}</div>`;
  const dz = $("#cozum-dayanak");                       // çözüm çekmecesi açıksa onu da güncelle
  if (dz) dz.innerHTML = ch || '<span class="m">Henüz madde işaretlemediniz. Mevzuat sonuçlarındaki ☐ kutusuyla ekleyin.</span>';
}
function mevKart(m) {
  const on = S.dayanak.has(m.id);
  return `<div class="item${on ? " secili" : ""}" data-m="${m.id}">
    <div class="doc-meta"><span class="doc-id"><button type="button" class="pick${on ? " on" : ""}" data-pick="${m.id}" data-baslik="${esc(m.baslik)}"
      aria-label="${esc(m.baslik)} dayanak seçimi" aria-pressed="${on}" title="${on ? "Dayanaklardan çıkar" : "Dayanak olarak işaretle"}"></button>${esc(m.id)}</span>
      <span>${m.mulga ? '<span class="badge b-mulga">MÜLGA</span> ' : ""}<span class="badge ${m.kaynak === "graf" ? "b-graf" : "b-vek"}">${m.kaynak}</span></span></div>
    <button type="button" class="doc-open">${esc(m.baslik)}</button>
    <div class="m">${esc(m.bolum || "")}${m.skor ? ` · skor ${m.skor}` : ""}${m.atiflar.length ? ` · atıf: ${m.atiflar.join(", ")}` : ""}</div>
    <div class="o">${esc(m.metin)}</div></div>`;
}
async function mevAra(e) {
  e?.preventDefault();
  const q = $("#mev-q").value.trim();
  if (!q) { $("#mev-q").focus(); return; }
  $("#mev-meta").className = "list-meta"; $("#mev-meta").textContent = "Aranıyor…";
  $("#mev-list").innerHTML = '<div class="skeleton"></div>'.repeat(3);
  try {
    const r = await post("/api/mevzuat", { q, mod: mevMod });
    $("#mev-meta").textContent = `${r.maddeler.length} madde · ${mevMod === "graph" ? "GraphRAG" : "düz RAG"} · “${q}”`;
    $("#mev-list").innerHTML = r.maddeler.map(mevKart).join("") || '<div class="empty">Sonuç yok</div>';
    miniGraf(r.graf);
    aramaKaydet(`Mevzuat araması: “${q}”`);
  } catch (err) {
    $("#mev-meta").className = "list-meta err"; $("#mev-meta").textContent = "Arama başarısız: " + err.message;
    $("#mev-list").innerHTML = "";
  }
}
$("#mev-form").addEventListener("submit", mevAra);

// ===================================================================== MÜVEKKİL GÖRÜŞMESİ (orta)
const msgs = $("#messages"), giris = $("#chat-in");
function balon(rol, html = "") {
  msgs.querySelector(".welcome")?.remove();
  const d = document.createElement("div"); d.className = `msg ${rol}`;
  d.innerHTML = `<div class="who">${rol === "user" ? "Avukat" : esc(S.ad)}</div><div class="txt">${html}</div>`;
  msgs.appendChild(d); msgs.scrollTop = msgs.scrollHeight; return d;
}
const kilit = (acik) => ["#chat-in", "#gonder-btn", "#cozum-btn"].forEach((s) => $(s).disabled = !acik);

post("/api/dava", { q: "", k: 100 }).then(({ davalar }) => {
  $("#vaka-dava").innerHTML = davalar.map((d) => `<option value="${d.id}">${d.id} · ${esc(d.dava_turu)}</option>`).join("");
});

$("#vaka-baslat").onclick = async () => {
  const b = $("#vaka-baslat"); b.disabled = true; b.textContent = "Müvekkil hazırlanıyor…";
  try {
    const sec = { dava_id: $("#vaka-dava").value, zorluk: $("#vaka-zorluk").value };
    const r = await post("/api/vaka/baslat", sec);
    Object.assign(S, { vaka: sec, ad: r.ad, gecmis: [], kayit: [], zaman: [], tur: 0, sonuc: null, baslangic: Date.now(),
                       bulunan: new Map(), atilan: new Map(), dayanak: new Map() });
    dayanakCiz();
    S.dosya = await fetch(`/api/vaka/${sec.dava_id}/dosya`).then((x) => x.json());
    msgs.innerHTML = "";
    $("#vaka-tag").textContent = `${sec.dava_id} · ${sec.zorluk}`;
    S.gecmis.push({ role: "assistant", content: r.ilk_mesaj });
    S.kayit.push({ rol: "bot", metin: r.ilk_mesaj, olgular: [] });
    balon("bot", esc(r.ilk_mesaj));
    olay("basla", `Görüşme başladı · ${r.ad}`);
    sayacGuncelle(); kilit(true); giris.focus();
    davaAra();                                       // aktif vaka emsal listesinden çıksın
    toast("Müvekkil geldi", `${r.ad} bürodaki yerini aldı. ${r.kritik_sayisi} kritik olguyu ortaya çıkarmaya çalışın.`, "info");
  } catch (e) { toast("Vaka başlatılamadı", e.message, "err"); }
  finally { b.disabled = false; b.textContent = "Görüşmeyi başlat"; }
};

async function gonder(metinAvukat) {
  if (!metinAvukat.trim() || !S.vaka) return;
  S.tur++;
  S.gecmis.push({ role: "user", content: metinAvukat });
  const kAv = { rol: "user", metin: metinAvukat, adimlar: [] };
  const kMu = { rol: "bot", metin: "", olgular: [], yaziyor: true };
  S.kayit.push(kAv, kMu);
  balon("user", esc(metinAvukat));
  const bot = balon("bot"); const txt = bot.querySelector(".txt"); txt.classList.add("typing");
  kilit(false);
  try {
    const res = await fetch("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ vaka: S.vaka, mesajlar: S.gecmis, bulunan: [...S.bulunan.keys()], atilan: [...S.atilan.keys()] }),
    });
    const rd = res.body.getReader(), dec = new TextDecoder(); let tampon = "";
    while (true) {
      const { done, value } = await rd.read(); if (done) break;
      tampon += dec.decode(value, { stream: true });
      let i;
      while ((i = tampon.indexOf("\n")) >= 0) {
        const satir = tampon.slice(0, i); tampon = tampon.slice(i + 1);
        if (!satir) continue;
        const ev = JSON.parse(satir);
        if (ev.tip === "parca") {
          kMu.metin += ev.metin; txt.innerHTML = marked.parse(kMu.metin); msgs.scrollTop = msgs.scrollHeight;
        } else if (ev.tip === "analiz") {
          kAv.etiket = ev.etiket; kAv.adimlar = ev.adimlar; kMu.olgular = ev.olgular;
          if (ev.olgular.length) {
            bot.classList.add("found");
            bot.insertAdjacentHTML("beforeend", `<div class="marks">${ev.olgular.map(() => `<span class="mark o">✓ kritik olgu</span>`).join("")}</div>`);
          }
          adimlariIsle(ev.adimlar); olgulariIsle(ev.olgular, { soru: kAv.metin, cevap: kMu.metin });
          if (ev.etiket) olay("soru", ev.etiket);
        } else if (ev.tip === "hata") {
          txt.insertAdjacentHTML("beforeend", `<p class="error-text">Hata: ${esc(ev.metin)}</p>`);
        }
      }
    }
  } catch (e) { toast("Bağlantı hatası", e.message, "err"); }
  finally {
    txt.classList.remove("typing"); kMu.yaziyor = false; kilit(true); giris.focus();
    S.gecmis.push({ role: "assistant", content: kMu.metin });
    egitmenCiz();
  }
}
$("#composer").addEventListener("submit", (e) => { e.preventDefault(); const s = giris.value; giris.value = ""; giris.style.height = "auto"; gonder(s); });
giris.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#composer").requestSubmit(); } });
giris.addEventListener("input", () => { giris.style.height = "auto"; giris.style.height = giris.scrollHeight + "px"; });

// ---- çözüm yazma
$("#cozum-btn").onclick = () => {
  $("#drawer-body").innerHTML = `<span class="tag">${esc(S.vaka.dava_id)} · ${esc(S.ad)}</span><h2>Hukuki Mütalaa</h2>
    <p class="m">Uyuşmazlığın niteliği, uygulanacak hükümler, ispat yükü, süreler ve beklenen sonuç (kabul/ret) hakkındaki görüşünüzü yazın.</p>
    <div class="lbl">Dayandığınız maddeler</div>
    <div class="chips" id="cozum-dayanak"></div>
    <label for="cozum-metin" class="lbl">Hukuki görüşünüz</label>
    <textarea class="input" id="cozum-metin" placeholder="Müvekkilimin durumunda…"></textarea>
    <button class="btn primary" id="cozum-gonder">Değerlendirmeye gönder</button>
    <div id="cozum-sonuc" aria-live="polite"></div>`;
  drawer.classList.add("open");
  dayanakCiz();
  $("#cozum-gonder").onclick = async () => {
    const b = $("#cozum-gonder"); b.disabled = true; b.textContent = "Değerlendiriliyor…";
    try {
      const r = await post("/api/vaka/degerlendir", { vaka: S.vaka, mesajlar: S.gecmis, cozum: $("#cozum-metin").value,
                                                      dayanaklar: [...S.dayanak.keys()] });
      S.sonuc = r; $("#cozum-sonuc").innerHTML = sonucHtml(r);
      olay("sonuc", `Çözüm gönderildi · ${r.puan}/100`);
    } catch (e) { toast("Değerlendirme başarısız", e.message, "err"); }
    finally { b.disabled = false; b.textContent = "Değerlendirmeye gönder"; }
  };
};
function sonucHtml(r) {
  const g = r.gorusme || {};
  return `<h3 class="report-title">Değerlendirme raporu</h3>
    <div class="card report-list"><div class="report-summary"><div class="score"><span class="sr-only">${esc(r.puan)}</span><span aria-hidden="true" class="score-number" style="--points:${Number(r.puan)}"></span><small>/100</small></div><b>Toplam puan</b></div>
    <div class="meter gold"><i style="width:${Number(r.puan)}%"></i></div>
    <p><span class="badge ${r.sonuc_dogru ? "b-kabul" : "b-ret"}">${r.sonuc_dogru ? "Doğru öngörü" : "Hatalı öngörü"}</span> · Gerçek karar: <b>${esc(r.gercek?.karar_yonu)}</b></p>
    <p class="m">Muhakeme ${r.analiz_puani ?? "–"}/100${r.madde_puani != null ? ` · Dayanak isabeti ${r.madde_puani}/100` : ""}</p>
    <h4>Doğru dayanaklar</h4><ul>${li(r.dogru_maddeler) || "<li>Yok</li>"}</ul>
    <h4>Eksik dayanaklar</h4><ul>${li(r.eksik_maddeler) || "<li>Yok</li>"}</ul>
    <h4>İsabetsiz dayanaklar</h4><ul>${li(r.isabetsiz_maddeler) || "<li>Yok</li>"}</ul>
    ${r.dis_maddeler?.length ? `<p class="m">4857 dışı hükümler (sistemde aranamaz, puana girmez): ${r.dis_maddeler.map(esc).join(", ")}</p>` : ""}</div>
  <div class="card"><h4>Görüşme tekniği · ${g.puan ?? "–"}/100</h4>
    <div class="meter"><i style="width:${Number(g.puan) || 0}%"></i></div>
    <p><b>Ortaya çıkardıklarınız</b></p><ul>${li(g.ortaya_cikan) || "<li>–</li>"}</ul><p><b>Kaçırdıklarınız</b></p><ul>${li(g.kacirilan) || "<li>–</li>"}</ul></div>
  <div class="card"><p><b>Güçlü yönler:</b> ${esc(r.guclu)}</p><p><b>Eksikler:</b> ${esc(r.eksik)}</p><p><b>Geri bildirim:</b> ${esc(r.geri_bildirim)}</p>
    <p class="m">Gerçek karar özeti: ${esc(r.gercek?.ozet)}</p></div>`;
}

// ===================================================================== EĞİTMEN PANELİ
function egitmenCiz() {
  if (!S.vaka || !S.dosya) return;
  const { profil: p, anahtar: a, karar: k } = S.dosya;
  const ko = a.kritik_olgular || [], da = a.dogru_adimlar || [];
  const yuzde = (n, t) => (t ? Math.round((100 * n) / t) : 0);
  const kirp = (s, n = 280) => (s && s.length > n ? s.slice(0, n - 1) + "…" : s || "");

  // ---- sol: vaka dosyası (gerçek karar, doğru adımlar, müvekkil dosyası)
  $("#eg-sol").innerHTML = `
    <div class="card gizli"><span class="badge ${k.karar_yonu === "KABUL" ? "b-kabul" : "b-ret"}">${k.karar_yonu}</span>
      <h4 style="margin-top:6px">${esc(k.id)} · ${esc(k.dava_turu)}</h4><p style="font-family:var(--serif)">${esc(k.ozet)}</p>
      <p class="m">${k.maddeler.map(esc).join(" · ")}</p><button class="btn" data-d="${k.id}">Karar metnini aç</button></div>
    <div class="card"><h4>Doğru adımlar · ${S.atilan.size}/${da.length}</h4>
      <div class="meter gold"><i style="width:${yuzde(S.atilan.size, da.length)}%"></i></div>
      <ul class="checklist">${da.map((x) => { const b = S.atilan.get(x.id); return `<li class="${b ? "ok" : ""}">
        <span class="box">${b ? "✓" : ""}</span><span>${esc(x.adim)}<span class="why">${x.tur === "arastirma" ? "Araştırma" : "Görüşme"}</span></span>
        ${b ? `<span class="when">${b.saat}</span>` : ""}</li>`; }).join("")}</ul></div>
    <details class="card"><summary>Müvekkil dosyası · ${esc(p.ad)}</summary>
      <p class="m">${esc(p.yas)} yaş · ${esc(p.meslek)} · karşı taraf: ${esc(p.karsi_taraf)}</p>
      <p><b>İstek:</b> ${esc(p.istek)}</p><p><b>Olaylar</b></p><ol>${li(p.olaylar)}</ol>
      <p><b>Sorulursa söyler</b></p><ul>${li(p.sorulursa_soyler)}</ul>
      <p><b>Belgeler</b></p><ul>${li(p.belgeler)}</ul><p><b>Bilmedikleri</b></p><ul>${li(p.bilmedikleri)}</ul></details>`;

  // ---- orta: gözlem raporu. Not alanı bir kez kurulur; yeniden çizimde yazılan not kaybolmasın.
  const orta = $("#eg-orta");
  if (orta.dataset.vaka !== S.vaka.dava_id) {
    orta.dataset.vaka = S.vaka.dava_id;
    orta.innerHTML = `<div id="eg-rapor" class="stack" style="gap:10px"></div>
      <label class="lbl" for="eg-not">Eğitmen notu</label>
      <textarea id="eg-not" class="input not-alani" placeholder="Öğrencinin görüşme tekniği, kaçırdığı noktalar, sonraki derste değinilecekler…"></textarea>`;
    let kayitli = ""; try { kayitli = localStorage.getItem(`mizan-not-${S.vaka.dava_id}`) || ""; } catch {}
    $("#eg-not").value = kayitli;
    $("#eg-not").oninput = (e) => { try { localStorage.setItem(`mizan-not-${S.vaka.dava_id}`, e.target.value); } catch {} };
  }
  const arama = S.zaman.filter((z) => z.tip === "arama").length;
  const verim = S.tur ? (S.bulunan.size / S.tur).toFixed(2) : "–";
  $("#eg-rapor").innerHTML = `
    <div class="kpis">
      <div class="kpi"><div class="k">Kritik olgu</div><div class="v">${S.bulunan.size}<small> / ${ko.length}</small></div>
        <div class="meter"><i style="width:${yuzde(S.bulunan.size, ko.length)}%"></i></div></div>
      <div class="kpi"><div class="k">Doğru adım</div><div class="v">${S.atilan.size}<small> / ${da.length}</small></div>
        <div class="meter gold"><i style="width:${yuzde(S.atilan.size, da.length)}%"></i></div></div>
      <div class="kpi"><div class="k">Soru</div><div class="v">${S.tur}</div></div>
      <div class="kpi"><div class="k">Araştırma</div><div class="v">${arama}</div></div>
      <div class="kpi" title="Soru başına ortaya çıkan kritik olgu"><div class="k">Olgu / soru</div><div class="v">${verim}</div></div>
    </div>
    <div class="lbl">Olgu kanıtları</div>
    ${ko.map((x) => { const b = S.bulunan.get(x.id); return b ? `
      <div class="kanit ok"><div class="kanit-h"><b>${x.id}</b><span class="badge b-kabul">Yakalandı · ${b.tur}. soru · ${b.saat}</span></div>
        <div class="olgu">${esc(x.olgu)}</div><div class="neden">${esc(x.neden)}</div>
        <blockquote class="alinti av"><span>Avukatın sorusu</span>${esc(kirp(b.soru, 220))}</blockquote>
        <blockquote class="alinti mu"><span>Müvekkilin beyanı</span>${esc(kirp(b.cevap))}</blockquote></div>` : `
      <div class="kanit yok"><div class="kanit-h"><b>${x.id}</b><span class="badge b-yok">Henüz ortaya çıkmadı</span></div>
        <div class="olgu">${esc(x.olgu)}</div><div class="neden">${esc(x.neden)}</div></div>`; }).join("")}
    ${S.sonuc ? `<div class="lbl">Değerlendirme</div>${sonucHtml(S.sonuc)}` : ""}`;

  // ---- sağ: akış
  const ikon = { basla: "Başlangıç", soru: "Soru", arama: "Araştırma", olgu: "Kritik olgu", adim: "Doğru adım", sonuc: "Sonuç" };
  $("#eg-sag").innerHTML = `<ul class="timeline">${S.zaman.slice().reverse().map((z) => `<li class="${z.tip}">
      <div class="ts">${z.saat} · ${ikon[z.tip] || z.tip}</div>${esc(z.metin)}</li>`).join("")}</ul>`;
}

// ===================================================================== BİLGİ GRAFI (tıkla-aç, Neo4j tarzı)
// Başta yalnız bölümler + konular görünür. Tık: komşuları dallandır / tekrar tık: topla. Çift tık: metni aç.
let ag = null, gNodes, gEdges, G = null, secili = null, komsuSet = new Set();
const gizliTur = new Set(["kanun"]), gizliKenar = new Set(["SONRAKI", "DEGISTIREN"]);
const acik = new Set();                 // dallandırılmış düğümler
const getiren = new Map();              // düğüm -> onu ekrana getiren düğümler kümesi
const KOK = (n) => n.tur === "bolum" || n.tur === "konu";
const KUTU = new Set(["bolum", "konu", "dava_turu"]);   // hap şeklinde, diğerleri daire
const MAKS_DAL = 40;
const kisalt = (s, n) => (s.length > n ? s.slice(0, n - 1) + "…" : s);
function koyu(hex, k = 0.72) {
  const v = parseInt(hex.slice(1), 16);
  return "#" + [16, 8, 0].map((s) => Math.round(((v >> s) & 255) * k).toString(16).padStart(2, "0")).join("");
}

async function grafYukle() {
  if (ag) return;
  const ham = await fetch("/api/graf").then((r) => r.json());
  G = { nodes: new Map(ham.nodes.map((n) => [n.id, n])), adj: new Map(), ham };
  ham.edges.forEach((e) => {
    for (const [a, b] of [[e.from, e.to], [e.to, e.from]]) {
      if (!G.adj.has(a)) G.adj.set(a, []);
      G.adj.get(a).push({ e, diger: b });
    }
  });
  gNodes = new vis.DataSet(); gEdges = new vis.DataSet();
  ag = new vis.Network($("#graf-canvas"), { nodes: gNodes, edges: gEdges }, {
    physics: { solver: "forceAtlas2Based", forceAtlas2Based: { gravitationalConstant: -85, springLength: 120, avoidOverlap: 0.6, damping: 0.5 },
               stabilization: { iterations: 150 }, minVelocity: 0.8 },
    interaction: { hover: true, tooltipDelay: 150, keyboard: false, hoverConnectedEdges: true },   // keyboard:true arama kutularının tuşlarını yutuyordu
  });
  let tikZaman = null;                  // tek tık / çift tık ayrımı
  ag.on("click", (p) => {
    const id = p.nodes[0];
    clearTimeout(tikZaman);
    if (!id) { if (!p.edges.length) sec(null); return; }
    tikZaman = setTimeout(() => { dalToggle(id); sec(id); }, 220);
  });
  ag.on("doubleClick", (p) => {
    clearTimeout(tikZaman); const id = p.nodes[0]; if (!id) return;
    davaMi(id) ? davaAc(id) : madMi(id) && maddeAc(id);
  });
  ag.on("hoverNode", () => { $("#graf-canvas").style.cursor = "pointer"; });
  ag.on("blurNode", () => { $("#graf-canvas").style.cursor = ""; });
  // araç çubuğu
  const zum = (k) => ag.moveTo({ scale: ag.getScale() * k, animation: { duration: 250 } });
  $("#gt-in").onclick = () => zum(1.25); $("#gt-out").onclick = () => zum(0.8);
  $("#gt-fit").onclick = () => ag.fit({ animation: { duration: 400 } });
  $("#gt-reset").onclick = grafSifirla;
  $("#gt-fizik").onclick = (e) => { const b = e.currentTarget; b.classList.toggle("on"); ag.setOptions({ physics: { enabled: b.classList.contains("on") } }); };
  // başlangıç noktaları: bölümler
  const bolumler = ham.nodes.filter((n) => n.tur === "bolum");
  $("#g-bolumler").innerHTML = bolumler.map((b, i) => `<button type="button" data-b="${b.id}"><span class="rn">${["I","II","III","IV","V","VI","VII","VIII","IX"][i] || i + 1}</span>${esc(kisalt(b.ad, 30))}<small>${(G.adj.get(b.id) || []).filter((x) => x.e.tur === "BOLUMDE").length}</small></button>`).join("");
  document.querySelectorAll("#g-bolumler button").forEach((b) => b.onclick = () => odakla(b.dataset.b, true));
  togglelar(); grafSifirla();
}
function gorunurKomsular(id) {
  return (G.adj.get(id) || []).filter(({ e, diger }) => !gizliKenar.has(e.tur) && !gizliTur.has(G.nodes.get(diger)?.tur));
}
// büyük graf düğümü: Neo4j tarzı (etiket içeride), seçim varken ilgisizler soluk
function gNode(id) {
  const n = G.nodes.get(id), c = RENK[n.tur] || "#888", kutu = KUTU.has(n.tur);
  const kalan = acik.has(id) ? 0 : gorunurKomsular(id).filter((x) => !gNodes.get(x.diger)).length;
  const ad = kutu ? kisalt(n.label, 28) : n.label;
  const sonuk = secili && id !== secili && !komsuSet.has(id);
  return {
    id, _tur: n.tur, hidden: gizliTur.has(n.tur),
    label: kalan ? `${ad}\n<i>+${kalan}</i>` : ad, title: `${TUR_AD[n.tur] || n.tur} · ${n.ad || n.label}`,
    shape: kutu ? "box" : "circle", margin: kutu ? { top: 8, bottom: 8, left: 14, right: 14 } : 9,
    widthConstraint: kutu ? { maximum: 190 } : { minimum: n.tur === "dis_madde" ? 30 : 38 },
    shapeProperties: { borderRadius: 0 },
    color: { background: c, border: acik.has(id) ? "#ac666b" : koyu(c),
             highlight: { background: c, border: "#332825" }, hover: { background: koyu(c, 0.88), border: "#332825" } },
    borderWidth: acik.has(id) ? 3.5 : 1.5, borderWidthSelected: 4,
    font: { color: "#ffffff", size: kutu ? 13 : 12, face: "Source Sans 3", multi: "html", ital: { color: "#e3e9f3", size: 10, face: "Source Sans 3" } },
    shadow: { enabled: true, color: "rgba(21,32,51,.22)", size: 10, x: 0, y: 3 },
    opacity: sonuk ? 0.16 : 1,
  };
}
function gEdge(e) {
  const v = visEdge(e), ilgili = secili && (e.from === secili || e.to === secili), sonuk = secili && !ilgili;
  return { ...v, _ham: e, hidden: gizliKenar.has(e.tur), label: ilgili ? KENAR_AD[e.tur] || e.tur : "",
           font: { size: 10.5, color: "#334155", strokeWidth: 4, strokeColor: "#ffffff", align: "middle", face: "Source Sans 3" },
           width: ilgili ? 2.6 : v.width, color: { ...v.color, opacity: sonuk ? 0.07 : ilgili ? 1 : v.color.opacity } };
}
function dugumEkle(id, yakin) {
  if (gNodes.get(id)) return;
  const pos = yakin ? ag.getPosition(yakin) : { x: 0, y: 0 };
  const r = 90 + Math.random() * 60, a = Math.random() * Math.PI * 2;
  gNodes.add({ ...gNode(id), x: pos.x + r * Math.cos(a), y: pos.y + r * Math.sin(a) });
  // ekrandaki diğer düğümlere olan kenarları da çiz
  gorunurKomsular(id).forEach(({ e, diger }) => { if (gNodes.get(diger)) { const v = gEdge(e); if (!gEdges.get(v.id)) gEdges.add(v); } });
}
function etiketleriYenile() {
  komsuSet = new Set(secili && gNodes.get(secili) ? ag.getConnectedNodes(secili) : []);
  if (secili && !gNodes.get(secili)) secili = null;
  gNodes.update(gNodes.getIds().map(gNode));
  gEdges.update(gEdges.get().map((x) => gEdge(x._ham)));
  $("#g-st-n").textContent = gNodes.get({ filter: (n) => !n.hidden }).length;
  $("#g-st-e").textContent = gEdges.get({ filter: (e) => !e.hidden }).length;
  $("#g-st-a").textContent = acik.size;
}
function sec(id) {
  secili = id; etiketleriYenile();
  if (id) grafDetay(id); else $("#g-detay").hidden = true;
}
function odakla(id, ac = false) {
  dugumEkle(id); if (ac && !acik.has(id)) dalToggle(id);
  sec(id);
  setTimeout(() => ag.focus(id, { scale: 1.15, animation: { duration: 500 } }), 250);
}

function dalToggle(id) {
  if (acik.has(id)) return topla(id);
  const komsu = gorunurKomsular(id).map((x) => x.diger).filter((d) => !gNodes.get(d));
  if (komsu.length > MAKS_DAL) toast("Çok fazla dal", `${komsu.length} komşudan ilk ${MAKS_DAL} tanesi açıldı.`, "info", 4000);
  acik.add(id);
  komsu.slice(0, MAKS_DAL).forEach((d) => {
    if (!getiren.has(d)) getiren.set(d, new Set());
    getiren.get(d).add(id); dugumEkle(d, id);
  });
  etiketleriYenile();
}
function topla(id) {
  acik.delete(id);
  const sil = (x) => {                                     // yalnız bu düğümün getirdiği, başka sahibi olmayan dallar
    for (const [d, sahip] of getiren) {
      if (!sahip.has(x)) continue;
      sahip.delete(x);
      if (!sahip.size && !acik.has(d) && !KOK(G.nodes.get(d))) {
        getiren.delete(d); gNodes.remove(d);
        gEdges.remove(gEdges.getIds({ filter: (e) => e.from === d || e.to === d }));
      }
    }
  };
  sil(id); etiketleriYenile();
}
function grafSifirla() {
  acik.clear(); getiren.clear(); gNodes.clear(); gEdges.clear(); secili = null; $("#g-detay").hidden = true;
  [...G.nodes.values()].filter(KOK).forEach((n) => dugumEkle(n.id));
  etiketleriYenile(); setTimeout(() => ag.fit({ animation: { duration: 500 } }), 300);
}
function togglelar() {
  const say = (xs) => xs.reduce((a, x) => ((a[x.tur] = (a[x.tur] || 0) + 1), a), {});
  const nt = say(G.ham.nodes), et = say(G.ham.edges);
  const sw = (key, t, ad, renk, n, kapali) => `<label class="sw" style="--c:${renk}"><input type="checkbox" data-${key}="${t}" ${kapali ? "" : "checked"}><span class="knob"></span>${ad}<small>${n}</small></label>`;
  $("#g-turler").innerHTML = Object.keys(nt).map((t) => sw("t", t, TUR_AD[t] || t, RENK[t], nt[t], gizliTur.has(t))).join("");
  $("#g-kenarlar").innerHTML = Object.keys(et).map((t) => sw("e", t, KENAR_AD[t] || t, KENAR[t], et[t], gizliKenar.has(t))).join("");
  document.querySelectorAll("#g-turler input").forEach((i) => i.onchange = () => {
    i.checked ? gizliTur.delete(i.dataset.t) : gizliTur.add(i.dataset.t); etiketleriYenile(); lejant();
  });
  document.querySelectorAll("#g-kenarlar input").forEach((i) => i.onchange = () => {
    i.checked ? gizliKenar.delete(i.dataset.e) : gizliKenar.add(i.dataset.e);
    // yeni açılan türün, ekrandaki düğümler arasındaki kenarlarını da çiz
    gNodes.getIds().forEach((id) => gorunurKomsular(id).forEach(({ e, diger }) => {
      if (gNodes.get(diger)) { const v = gEdge(e); if (!gEdges.get(v.id)) gEdges.add(v); }
    }));
    etiketleriYenile();
  });
  lejant();
}
function lejant() {
  $("#g-legend").innerHTML = Object.keys(TUR_AD).filter((t) => !gizliTur.has(t))
    .map((t) => `<span><i class="${KUTU.has(t) ? "box" : ""}" style="background:${RENK[t]}"></i>${TUR_AD[t]}</span>`).join("");
}
async function grafDetay(id) {
  const n = G.nodes.get(id), c = RENK[n.tur] || "#888";
  const gruplar = {};
  (G.adj.get(id) || []).forEach(({ e }) => { gruplar[e.tur] = (gruplar[e.tur] || 0) + 1; });
  const ac = davaMi(id) ? `data-d="${id}"` : madMi(id) ? `data-m="${id}"` : "";
  const kart = $("#g-detay"); kart.hidden = false; kart.style.setProperty("--c", c);
  kart.innerHTML = `<button class="x" id="g-kapat" aria-label="Kapat">×</button>
    <span class="tag" style="color:${c};border-color:${c}55;background:${c}14">${TUR_AD[n.tur] || n.tur}</span>
    <h3>${esc(n.label)}</h3><div class="sub">${esc(n.ad || "")}</div>
    <div class="snip" id="g-snip" hidden></div>
    <div class="g-rel">${Object.entries(gruplar).map(([t, k]) => `<div><span>${KENAR_AD[t] || t}</span><b>${k}</b></div>`).join("")}</div>
    <div class="g-actions">
      <button class="btn primary" id="g-dal">${acik.has(id) ? "Dalları topla" : "Dallandır"}</button>
      ${ac ? `<button class="btn" ${ac}>Metni aç</button>` : ""}
      <button class="btn" id="g-odak">Odakla</button>
    </div>`;
  $("#g-kapat").onclick = () => sec(null);
  $("#g-dal").onclick = () => { dalToggle(id); sec(id); };
  $("#g-odak").onclick = () => ag.focus(id, { scale: 1.3, animation: { duration: 400 } });
  // kısa metin önizlemesi
  const snip = (t) => { const s = $("#g-snip"); if (s && secili === id) { s.textContent = t; s.hidden = false; } };
  if (madMi(id)) fetch(`/api/madde/${id}`).then((r) => r.json()).then((m) => snip(m.metin.slice(0, 380)));
  else if (davaMi(id)) fetch(`/api/dava/${id}`).then((r) => r.json()).then((d) => snip(`${d.karar_yonu} · ${d.ozet}`));
}
$("#g-form").addEventListener("submit", (e) => {
  e.preventDefault(); if (!ag) return;
  const q = $("#g-ara").value.trim().toLocaleLowerCase("tr"); if (!q) return;
  const hepsi = [...G.nodes.values()];
  const n = hepsi.find((x) => x.id.toLocaleLowerCase("tr") === q) || hepsi.find((x) => (x.ad || "").toLocaleLowerCase("tr").includes(q));
  if (!n) { toast("Bulunamadı", `“${q}” ile eşleşen düğüm yok.`, "err", 3000); return; }
  odakla(n.id, true);
});
