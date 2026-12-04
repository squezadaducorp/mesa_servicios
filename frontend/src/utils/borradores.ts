import { useCallback, useEffect, useRef, useState } from "react";

/**
 * Borradores de lo que el usuario está escribiendo (comentarios, motivos, nuevo ticket).
 *
 * - El texto se guarda en el navegador (localStorage) por usuario y por pantalla/ticket, así sobrevive a
 *   cambiar de pantalla, recargar, cerrar la pestaña o un cierre de sesión por inactividad.
 * - Los archivos y capturas no caben en localStorage: se guardan en la memoria de la pestaña. Sobreviven a
 *   cambiar de pantalla dentro de la Mesa, pero no a recargar o cerrar la pestaña (para eso está el aviso al salir).
 * - Se borran al enviar, al pulsar «Descartar»/«Cancelar», al cerrar sesión desde el menú y a los 7 días.
 */

const PREFIJO = "aducorp.borrador.";
const VIGENCIA_MS = 7 * 24 * 60 * 60 * 1000;

interface Guardado<T> {
  v: T;
  t: number;
}

const claveDe = (usuarioId: number | string, clave: string) => `${PREFIJO}${usuarioId}.${clave}`;

function leer<T>(k: string): T | undefined {
  try {
    const crudo = localStorage.getItem(k);
    if (!crudo) return undefined;
    const g = JSON.parse(crudo) as Guardado<T>;
    if (!g || typeof g.t !== "number" || Date.now() - g.t > VIGENCIA_MS) {
      localStorage.removeItem(k);
      return undefined;
    }
    return g.v;
  } catch {
    return undefined;
  }
}

function escribir<T>(k: string, v: T) {
  try {
    localStorage.setItem(k, JSON.stringify({ v, t: Date.now() } satisfies Guardado<T>));
  } catch {
    /* almacenamiento lleno o no disponible: el borrador sigue en pantalla */
  }
}

function quitar(k: string) {
  try {
    localStorage.removeItem(k);
  } catch {
    /* almacenamiento no disponible */
  }
}

// Archivos pendientes de enviar, en la memoria de la pestaña
const archivosEnMemoria = new Map<string, File[]>();

export const borradores = {
  leer: <T>(usuarioId: number | string, clave: string) => leer<T>(claveDe(usuarioId, clave)),
  guardar: <T>(usuarioId: number | string, clave: string, v: T) => escribir(claveDe(usuarioId, clave), v),
  borrar(usuarioId: number | string, clave: string) {
    quitar(claveDe(usuarioId, clave));
    archivosEnMemoria.delete(claveDe(usuarioId, clave));
  },
  archivos: (usuarioId: number | string, clave: string): File[] => archivosEnMemoria.get(claveDe(usuarioId, clave)) ?? [],
  guardarArchivos(usuarioId: number | string, clave: string, archivos: File[]) {
    const k = claveDe(usuarioId, clave);
    if (archivos.length) archivosEnMemoria.set(k, archivos);
    else archivosEnMemoria.delete(k);
  },
  /** Al cerrar sesión desde el menú: no dejar lo escrito en un equipo que puede usar otra persona. */
  borrarDelUsuario(usuarioId: number | string) {
    const p = `${PREFIJO}${usuarioId}.`;
    try {
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        if (k?.startsWith(p)) localStorage.removeItem(k);
      }
    } catch {
      /* almacenamiento no disponible */
    }
    for (const k of [...archivosEnMemoria.keys()]) if (k.startsWith(p)) archivosEnMemoria.delete(k);
  },
  /** Quita borradores vencidos (de cualquier usuario). */
  purgar() {
    try {
      for (let i = localStorage.length - 1; i >= 0; i--) {
        const k = localStorage.key(i);
        if (k?.startsWith(PREFIJO)) leer(k);
      }
    } catch {
      /* almacenamiento no disponible */
    }
  },
};

const iguales = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/**
 * Como useState, pero el valor se guarda como borrador mientras se escribe y se recupera al volver.
 * Con `clave` null no guarda nada (p. ej. diálogo cerrado o sin sesión).
 * Devuelve [valor, cambiar, descartar, recuperado]; `recuperado` es true si al abrir había un borrador guardado.
 */
export function useBorrador<T>(usuarioId: number | undefined, clave: string | null, inicial: T) {
  const k = usuarioId != null && clave ? claveDe(usuarioId, clave) : null;
  const inicialRef = useRef(inicial);
  inicialRef.current = inicial;
  const cargar = (kk: string | null) => {
    const g = kk ? leer<T>(kk) : undefined;
    return { valor: g ?? inicialRef.current, recuperado: g !== undefined && !iguales(g, inicialRef.current) };
  };
  const [estado, setEstado] = useState(() => ({ k, ...cargar(k) }));
  // Cambió el ticket o el diálogo: cargar su propio borrador
  if (estado.k !== k) {
    const nuevo = { k, ...cargar(k) };
    setEstado(nuevo);
  }
  const valor = estado.k === k ? estado.valor : cargar(k).valor;

  // Guardar en cada cambio (es texto corto; escribir en localStorage es inmediato)
  useEffect(() => {
    if (!k || estado.k !== k) return;
    if (iguales(estado.valor, inicialRef.current)) quitar(k);
    else escribir(k, estado.valor);
  }, [k, estado]);

  const cambiar = useCallback((v: T | ((anterior: T) => T)) => {
    setEstado((e) => ({ ...e, valor: typeof v === "function" ? (v as (a: T) => T)(e.valor) : v }));
  }, []);
  const descartar = useCallback(() => {
    if (k) {
      quitar(k);
      archivosEnMemoria.delete(k);
    }
    setEstado({ k, valor: inicialRef.current, recuperado: false });
  }, [k]);
  const marcarVisto = useCallback(() => setEstado((e) => ({ ...e, recuperado: false })), []);

  return [valor, cambiar, descartar, estado.k === k && estado.recuperado, marcarVisto] as const;
}

/** Archivos pendientes que sobreviven a cambiar de pantalla (en memoria de la pestaña). */
export function useArchivosBorrador(usuarioId: number | undefined, clave: string | null) {
  const listo = usuarioId != null && !!clave;
  const [estado, setEstado] = useState(() => ({ clave, archivos: listo ? borradores.archivos(usuarioId!, clave!) : [] }));
  if (estado.clave !== clave) setEstado({ clave, archivos: listo ? borradores.archivos(usuarioId!, clave!) : [] });
  const archivos = estado.clave === clave ? estado.archivos : [];
  const cambiar = useCallback(
    (f: File[] | ((anterior: File[]) => File[])) => {
      setEstado((e) => {
        const nuevos = typeof f === "function" ? f(e.archivos) : f;
        if (usuarioId != null && e.clave) borradores.guardarArchivos(usuarioId, e.clave, nuevos);
        return { ...e, archivos: nuevos };
      });
    },
    [usuarioId],
  );
  return [archivos, cambiar] as const;
}

/**
 * Aviso del navegador al recargar o cerrar la pestaña con cambios sin enviar.
 * (El texto ya queda guardado como borrador; el aviso protege sobre todo los archivos adjuntos.)
 */
export function useAvisoSalir(hayCambios: boolean) {
  useEffect(() => {
    if (!hayCambios) return;
    const alSalir = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = ""; // navegadores antiguos
    };
    window.addEventListener("beforeunload", alSalir);
    return () => window.removeEventListener("beforeunload", alSalir);
  }, [hayCambios]);
}
