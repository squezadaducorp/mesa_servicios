import { useEffect, useLayoutEffect, useRef, useState, type ClipboardEvent, type ReactNode } from "react";
import { Box, IconButton, Menu, MenuItem, Stack, Tooltip, Typography } from "@mui/material";
import FormatBoldIcon from "@mui/icons-material/FormatBold";
import FormatItalicIcon from "@mui/icons-material/FormatItalic";
import FormatUnderlinedIcon from "@mui/icons-material/FormatUnderlined";
import FormatColorTextIcon from "@mui/icons-material/FormatColorText";
import FormatListBulletedIcon from "@mui/icons-material/FormatListBulleted";
import FormatClearIcon from "@mui/icons-material/FormatClear";
import { COLORES, ETIQUETA } from "./PasosArticulo";

/*
 * Editor de comentarios con formato, como en Word: el usuario ve negrita, cursiva, subrayado, color y viñetas,
 * nunca marcas. Por dentro se guarda como texto con las mismas marcas de los artículos ([b] [i] [u] [color=#…] y
 * líneas «• »), así el borrador, las respuestas rápidas, el correo y la campana siguen funcionando igual y en
 * pantalla se dibuja sin HTML (TextoConFormato).
 */

type Estilo = { b: boolean; i: boolean; u: boolean; color: string | null };

const escapar = (t: string) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");

function aHex(c: string): string | null {
  const s = c.trim().toLowerCase();
  if (/^#[0-9a-f]{6}$/.test(s)) return s.toUpperCase();
  const m = s.match(/^rgba?\((\d+),\s*(\d+),\s*(\d+)/);
  if (!m) return null;
  return "#" + [m[1], m[2], m[3]].map((n) => Number(n).toString(16).padStart(2, "0")).join("").toUpperCase();
}

/** Texto con marcas → HTML del editor (texto escapado; solo b, i, u, font, div, ul y li). */
export function marcasAHtml(texto: string): string {
  const abiertas: { tag: string; color?: string }[] = [];
  const abrir = (x: { tag: string; color?: string }) => (x.tag === "color" ? `<font color="${x.color}">` : `<${x.tag}>`);
  const cerrar = (x: { tag: string }) => (x.tag === "color" ? "</font>" : `</${x.tag}>`);
  const linea = (l: string) => {
    let html = abiertas.map(abrir).join("");
    let ultimo = 0;
    for (const m of l.matchAll(new RegExp(ETIQUETA.source, "g"))) {
      html += escapar(l.slice(ultimo, m.index));
      ultimo = (m.index ?? 0) + m[0].length;
      const tag = m[2];
      if (m[1] !== "/") {
        if (tag === "color" && !m[3]) continue;
        const x = { tag, color: m[3] };
        abiertas.push(x);
        html += abrir(x);
      } else {
        const i = abiertas.map((x) => x.tag).lastIndexOf(tag);
        if (i < 0) continue;
        const quitadas = abiertas.splice(i);
        html += [...quitadas].reverse().map(cerrar).join("") + quitadas.slice(1).map(abrir).join("");
        abiertas.push(...quitadas.slice(1));
      }
    }
    html += escapar(l.slice(ultimo));
    html += [...abiertas].reverse().map(cerrar).join("");
    return html || "<br>";
  };
  const partes: string[] = [];
  let enLista = false;
  for (const l of texto.split("\n")) {
    const vineta = l.startsWith("• ");
    if (vineta && !enLista) partes.push("<ul>");
    if (!vineta && enLista) partes.push("</ul>");
    enLista = vineta;
    partes.push(vineta ? `<li>${linea(l.slice(2))}</li>` : `<div>${linea(l)}</div>`);
  }
  if (enLista) partes.push("</ul>");
  return partes.join("");
}

const BLOQUES = new Set(["DIV", "P", "LI", "UL", "OL", "H1", "H2", "H3", "H4", "H5", "H6", "BLOCKQUOTE", "PRE"]);

/** HTML del editor → texto con marcas. */
export function htmlAMarcas(raiz: HTMLElement): string {
  let out = "";
  const estiloDe = (el: HTMLElement, e: Estilo): Estilo => {
    const n = { ...e };
    const tag = el.tagName;
    if (tag === "B" || tag === "STRONG") n.b = true;
    if (tag === "I" || tag === "EM") n.i = true;
    if (tag === "U") n.u = true;
    if (tag === "FONT" && el.getAttribute("color")) n.color = aHex(el.getAttribute("color")!) ?? n.color;
    const st = el.style;
    if (st) {
      if (st.fontWeight === "bold" || Number(st.fontWeight) >= 600) n.b = true;
      if (st.fontWeight === "normal" || (st.fontWeight && Number(st.fontWeight) < 600)) n.b = false;
      if (st.fontStyle === "italic") n.i = true;
      if (st.textDecorationLine?.includes("underline") || st.textDecoration?.includes("underline")) n.u = true;
      if (st.color) n.color = aHex(st.color) ?? n.color;
    }
    return n;
  };
  const texto = (t: string, e: Estilo) => {
    if (!t) return;
    let s = t.replace(/ /g, " ").replace(/​/g, "");
    if (!s) return;
    if (e.u) s = `[u]${s}[/u]`;
    if (e.i) s = `[i]${s}[/i]`;
    if (e.b) s = `[b]${s}[/b]`;
    if (e.color) s = `[color=${e.color}]${s}[/color]`;
    out += s;
  };
  const recorrer = (n: Node, e: Estilo) => {
    if (n.nodeType === Node.TEXT_NODE) return texto(n.textContent ?? "", e);
    if (!(n instanceof HTMLElement)) return;
    if (n.tagName === "BR") {
      const padre = n.parentElement;
      const ultimoDelBloque = padre && padre !== raiz && BLOQUES.has(padre.tagName) && n === padre.lastChild;
      if (!ultimoDelBloque) out += "\n";
      return;
    }
    const bloque = BLOQUES.has(n.tagName);
    if (bloque && out && !out.endsWith("\n")) out += "\n";
    const inicio = out.length;
    if (n.tagName === "LI") out += "• ";
    const ne = estiloDe(n, e);
    n.childNodes.forEach((c) => recorrer(c, ne));
    if (bloque && n.tagName !== "UL" && n.tagName !== "OL" && (out.length === inicio || !out.endsWith("\n"))) out += "\n";
  };
  raiz.childNodes.forEach((c) => recorrer(c, { b: false, i: false, u: false, color: null }));
  // Une marcas iguales seguidas: [b]a[/b][b]b[/b] → [b]ab[/b]
  let anterior = "";
  while (anterior !== out) {
    anterior = out;
    out = out.replace(/\[\/(b|i|u)\]\[\1\]/g, "").replace(/\[\/color\]\[color=(#[0-9A-F]{6})\]/g, (m, c, i, s: string) => {
      const abierto = s.lastIndexOf("[color=", i);
      return s.slice(abierto + 7, abierto + 14) === c ? "" : m;
    });
  }
  return out.replace(/\n$/, "");
}

const cursorAlFinal = (el: HTMLElement) => {
  const r = document.createRange();
  r.selectNodeContents(el);
  r.collapse(false);
  const s = window.getSelection();
  s?.removeAllRanges();
  s?.addRange(r);
};

interface Props {
  valor: string;
  onCambio: (v: string, el: HTMLElement) => void;
  placeholder?: string;
  onPaste?: (e: ClipboardEvent<HTMLDivElement>) => void;
  ayuda?: string;
  minAlto?: number;
}

export function EditorFormato({ valor, onCambio, placeholder, onPaste, ayuda, minAlto = 92 }: Props) {
  const ref = useRef<HTMLDivElement>(null);
  const emitido = useRef<string | null>(null);
  const seleccion = useRef<Range | null>(null);
  const [menuColor, setMenuColor] = useState<HTMLElement | null>(null);
  const [vacio, setVacio] = useState(!valor);
  const [foco, setFoco] = useState(false);

  // Cambio que viene de fuera (borrador recuperado, respuesta rápida, sugerencia de IA, enviar): redibujar
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el || valor === emitido.current) return;
    el.innerHTML = valor ? marcasAHtml(valor) : "";
    emitido.current = valor;
    setVacio(!valor);
    if (document.activeElement === el) cursorAlFinal(el);
  }, [valor]);

  useEffect(() => {
    try {
      document.execCommand("defaultParagraphSeparator", false, "div");
      document.execCommand("styleWithCSS", false, "false");
    } catch {
      /* navegador sin soporte: se usan los valores por omisión */
    }
  }, []);

  const avisar = () => {
    const el = ref.current;
    if (!el) return;
    const v = htmlAMarcas(el);
    emitido.current = v;
    setVacio(!el.textContent?.replace(/​/g, "") && !el.querySelector("li"));
    onCambio(v, el);
  };
  const comando = (cmd: string, arg?: string) => {
    const el = ref.current;
    if (!el) return;
    el.focus();
    if (seleccion.current) {
      const s = window.getSelection();
      s?.removeAllRanges();
      s?.addRange(seleccion.current);
      seleccion.current = null;
    }
    document.execCommand(cmd, false, arg);
    avisar();
  };
  const guardarSeleccion = () => {
    const s = window.getSelection();
    if (s?.rangeCount && ref.current?.contains(s.anchorNode)) seleccion.current = s.getRangeAt(0).cloneRange();
  };
  const boton = (titulo: string, icono: ReactNode, accion: () => void) => (
    <Tooltip title={titulo}>
      {/* onMouseDown evita que el editor pierda la selección */}
      <IconButton size="small" aria-label={titulo.replace(/ \(.*\)$/, "")} onMouseDown={(e) => e.preventDefault()} onClick={accion}>{icono}</IconButton>
    </Tooltip>
  );

  return (
    <Box>
      <Box sx={{
        border: foco ? "2px solid" : "1px solid", borderColor: foco ? "primary.main" : "rgba(0,0,0,0.23)", borderRadius: 1,
        m: foco ? 0 : "1px", "&:hover": foco ? undefined : { borderColor: "text.primary" }, bgcolor: "background.paper",
      }}>
        <Stack direction="row" sx={{ alignItems: "center", gap: 0.25, px: 0.75, py: 0.25, borderBottom: "1px solid #E3E8F0", bgcolor: "#FAFBFD", borderRadius: "4px 4px 0 0", flexWrap: "wrap" }}>
          {boton("Negrita (Ctrl+B)", <FormatBoldIcon fontSize="small" />, () => comando("bold"))}
          {boton("Cursiva (Ctrl+I)", <FormatItalicIcon fontSize="small" />, () => comando("italic"))}
          {boton("Subrayado (Ctrl+U)", <FormatUnderlinedIcon fontSize="small" />, () => comando("underline"))}
          {boton("Color del texto", <FormatColorTextIcon fontSize="small" />, () => {
            guardarSeleccion();
            setMenuColor(ref.current);
          })}
          {boton("Lista con viñetas", <FormatListBulletedIcon fontSize="small" />, () => comando("insertUnorderedList"))}
          <Box sx={{ width: "1px", alignSelf: "stretch", bgcolor: "#E3E8F0", mx: 0.5, my: 0.5 }} />
          {boton("Quitar formato", <FormatClearIcon fontSize="small" />, () => comando("removeFormat"))}
        </Stack>
        <Box sx={{ position: "relative" }}>
          {vacio && placeholder && (
            <Typography sx={{ position: "absolute", top: 12, left: 14, color: "text.disabled", pointerEvents: "none" }}>{placeholder}</Typography>
          )}
          <Box
            ref={ref}
            contentEditable
            suppressContentEditableWarning
            role="textbox"
            aria-multiline="true"
            aria-label={placeholder ?? "Comentario"}
            spellCheck
            onInput={avisar}
            onFocus={() => setFoco(true)}
            onBlur={() => setFoco(false)}
            onPaste={(e: ClipboardEvent<HTMLDivElement>) => {
              onPaste?.(e);
              if (e.defaultPrevented) return;
              // Se pega solo el texto (sin estilos de Word o de páginas web)
              e.preventDefault();
              document.execCommand("insertText", false, e.clipboardData.getData("text/plain"));
            }}
            onDrop={(e) => {
              if (e.dataTransfer.types.includes("Files")) return;   // archivos: los recibe el recuadro del comentario
              e.preventDefault();
              document.execCommand("insertText", false, e.dataTransfer.getData("text/plain"));
            }}
            sx={{
              minHeight: minAlto, maxHeight: 420, overflowY: "auto", px: "14px", py: "12px", outline: "none",
              typography: "body1", wordBreak: "break-word", whiteSpace: "pre-wrap",
              "& ul": { my: 0, pl: 3 }, "& div, & p": { m: 0 },
            }}
          />
        </Box>
      </Box>
      {ayuda && <Typography variant="caption" color="text.secondary" sx={{ display: "block", mt: 0.5, mx: "14px" }}>{ayuda}</Typography>}
      <Menu anchorEl={menuColor} open={!!menuColor} onClose={() => setMenuColor(null)} disableAutoFocus disableRestoreFocus>
        {COLORES.map((c) => (
          <MenuItem key={c.valor} onClick={() => {
            setMenuColor(null);
            comando("foreColor", c.valor);
          }}>
            <Box sx={{ width: 14, height: 14, borderRadius: "50%", bgcolor: c.valor, mr: 1.2 }} />
            <Typography variant="body2" sx={{ color: c.valor, fontWeight: 600 }}>{c.nombre}</Typography>
          </MenuItem>
        ))}
      </Menu>
    </Box>
  );
}
