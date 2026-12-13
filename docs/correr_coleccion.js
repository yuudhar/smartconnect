// Corre la colección de Apidog (docs/apidog_smartconnect.json, formato Postman v2.1) con sus pruebas, carpeta por carpeta.
//
// Uso (Node 18 o superior, sin instalar nada):
//   node docs/correr_coleccion.js                                          local: http://127.0.0.1:8000, lectores "local"
//   node docs/correr_coleccion.js --base https://<dominio> --sufijo-lectores <CLAVE_LECTORES>
//   node docs/correr_coleccion.js --carpetas A,N,O,P                       solo esas carpetas, en orden
//
// La contraseña de las cuentas de prueba (CLAVE_PRUEBA del servidor) se pide por teclado o se toma de la variable
// SMARTCONNECT_CLAVE. Antes de correrla entera, deja los datos limpios en el servidor:
//   python manage.py cargar_datos --reset && python manage.py semillas
// (la colección crea y modifica registros; una segunda pasada sin reiniciar falla en los pasos que crean datos).
const fs = require("fs");
const path = require("path");
const readline = require("readline");

function opciones() {
  const o = { base: "http://127.0.0.1:8000", sufijo: "local", carpetas: null };
  const a = process.argv.slice(2);
  for (let i = 0; i < a.length; i++) {
    if (a[i] === "--base") o.base = a[++i].replace(/\/$/, "");
    else if (a[i] === "--sufijo-lectores") o.sufijo = a[++i];
    else if (a[i] === "--carpetas") o.carpetas = a[++i].toUpperCase().split(",").map((s) => s.trim());
    else { console.log("Opciones: --base <url> --sufijo-lectores <clave> --carpetas A,B,..."); process.exit(2); }
  }
  return o;
}

function pedirClave() {
  if (process.env.SMARTCONNECT_CLAVE) return Promise.resolve(process.env.SMARTCONNECT_CLAVE);
  const rl = readline.createInterface({ input: process.stdin, output: process.stdout, terminal: true });
  return new Promise((res) => {
    rl._writeToOutput = (s) => { if (s.includes("Contraseña")) rl.output.write(s); };   // no muestra lo que se escribe
    rl.question("Contraseña de las cuentas de prueba: ", (c) => { rl.close(); console.log(); res(c); });
  });
}

function expect(v) {
  const o = {
    to: {
      eql: (x) => { if (JSON.stringify(v) !== JSON.stringify(x)) throw new Error(`esperado ${JSON.stringify(x)}, vino ${JSON.stringify(v)}`); },
      be: {}, have: {},
    },
  };
  Object.defineProperty(o.to.be, "ok", { get() { if (!v) throw new Error(`no es verdadero: ${JSON.stringify(v)}`); return true; } });
  return o;
}

(async () => {
  const o = opciones();
  const col = JSON.parse(fs.readFileSync(path.join(__dirname, "apidog_smartconnect.json"), "utf8"));
  const vars = {};
  for (const v of col.variable || []) vars[v.key] = v.value;
  const lector = (p) => `lector-${p}-${o.sufijo}`;
  Object.assign(vars, {
    base_url: o.base, clave_prueba: await pedirClave(),
    clave_lector_peatonal_norte: lector("peatonal-norte"), clave_lector_hall_a: lector("hall-a"),
    clave_lector_puerta_casa7: lector("puerta-casa7"), clave_lector_principal_d001: lector("principal-d001"),
    clave_lector_servicio_d001: lector("servicio-d001"),
  });
  const sub = (s) => (s || "").replace(/\{\{(\w+)\}\}/g, (_, k) => (k in vars ? vars[k] : `{{${k}}}`));

  const carpetas = col.item.filter((c) => !o.carpetas || o.carpetas.includes(c.name.trim()[0].toUpperCase()));
  if (!carpetas.length) { console.log("No hay carpetas con esas letras."); process.exit(2); }
  console.log(`Colección contra ${o.base}\n`);
  let total = 0, buenas = 0;
  for (const carpeta of carpetas) {
    let ok = 0;
    const malos = [];
    for (const it of carpeta.item) {
      const r = it.request;
      const url = sub(typeof r.url === "string" ? r.url : r.url.raw);
      const headers = {};
      for (const h of r.header || []) if (!h.disabled) headers[h.key] = sub(h.value);
      const op = { method: r.method, headers };
      if (r.body && r.body.mode === "raw" && r.body.raw) op.body = sub(r.body.raw);
      let res, texto;
      try {
        res = await fetch(url, op);
        texto = Buffer.from(await res.arrayBuffer()).toString("utf8");
      } catch (e) { malos.push(`${it.name}: sin conexión (${e.cause ? e.cause.code || e.cause.message : e.message})`); continue; }
      const fallas = [];
      const pm = {
        test: (n, f) => { try { f(); } catch (e) { fallas.push(`${n}: ${e.message}`); } },
        expect,
        collectionVariables: { set: (k, v) => { vars[k] = v; }, get: (k) => vars[k] },
        response: {
          code: res.status,
          json: () => JSON.parse(texto),
          headers: { get: (k) => res.headers.get(k) },
          to: { have: { status: (s) => { if (res.status !== s) throw new Error(`HTTP ${res.status}: ${texto.slice(0, 200)}`); } } },
        },
      };
      for (const e of it.event || []) {
        if (e.listen !== "test") continue;
        try { new Function("pm", e.script.exec.join("\n"))(pm); } catch (err) { fallas.push(`script: ${err.message}`); }
      }
      if (fallas.length) malos.push(`${it.name}\n      ${fallas.join("\n      ")}`); else ok++;
    }
    total += carpeta.item.length; buenas += ok;
    console.log(`${ok === carpeta.item.length ? "OK   " : "FALLA"} ${carpeta.name}: ${ok}/${carpeta.item.length}`);
    for (const m of malos) console.log(`    ✗ ${m}`);
  }
  console.log(`\nTotal: ${buenas}/${total} solicitudes sin fallas`);
  process.exit(buenas === total ? 0 : 1);
})();
