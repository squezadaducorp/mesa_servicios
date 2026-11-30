import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert, Box, Button, Checkbox, Chip, Dialog, DialogActions, DialogContent, DialogTitle, IconButton, MenuItem, Paper, Stack, Table, TableBody,
  FormControlLabel, InputAdornment, Radio, RadioGroup, TableCell, TableContainer, TableHead, TableRow, TextField, Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/Delete";
import { del, get, post, put } from "../../api/client";
import { useCatalogos } from "../../api/hooks";
import type { ExcepcionCalendario, Horario, PoliticaSla, Tramo } from "../../api/types";
import { mensajeError, useAviso } from "../../components/Aviso";
import { Cargando, Encabezado } from "../../components/Comunes";
import { PrioridadChip } from "../../components/Chips";
import { fecha } from "../../utils/formato";

const DIAS = ["", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"];
const h = (min: number) => +(min / 60).toFixed(2);
const hhmm = (t: string) => t.slice(0, 5);

function Prioridades() {
  const cat = useCatalogos();
  const qc = useQueryClient();
  const avisar = useAviso();
  const [edit, setEdit] = useState<Record<number, { r: number; s: number }>>({});
  const guardar = useMutation({
    mutationFn: async () => {
      for (const [id, v] of Object.entries(edit)) await put(`/admin/sla/prioridades/${id}`, { sla_respuesta_min: Math.round(v.r * 60), sla_resolucion_min: Math.round(v.s * 60) });
    },
    onSuccess: () => {
      setEdit({});
      qc.invalidateQueries({ queryKey: ["catalogos"] });
      avisar("SLA actualizado. Aplica a los tickets nuevos y a los que cambien de prioridad.");
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  return (
    <Paper sx={{ p: 2.5 }}>
      <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 1.5 }}>
        <Typography variant="h6">SLA por prioridad</Typography>
        <Button variant="contained" size="small" disabled={!Object.keys(edit).length || guardar.isPending} onClick={() => guardar.mutate()}>
          Guardar
        </Button>
      </Stack>
      <TableContainer>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Prioridad</TableCell>
              <TableCell>Primera respuesta (h)</TableCell>
              <TableCell>Resolución (h)</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {(cat.data?.prioridades ?? []).map((p) => {
              const v = edit[p.id] ?? { r: h(p.sla_respuesta_min), s: h(p.sla_resolucion_min) };
              return (
                <TableRow key={p.id}>
                  <TableCell>
                    <PrioridadChip codigo={p.codigo} nombre={p.nombre} />
                  </TableCell>
                  <TableCell>
                    <TextField type="number" value={v.r} onChange={(e) => setEdit({ ...edit, [p.id]: { ...v, r: Number(e.target.value) } })} slotProps={{ htmlInput: { min: 0.25, step: 0.25 } }} sx={{ width: 120 }} />
                  </TableCell>
                  <TableCell>
                    <TextField type="number" value={v.s} onChange={(e) => setEdit({ ...edit, [p.id]: { ...v, s: Number(e.target.value) } })} slotProps={{ htmlInput: { min: 0.5, step: 0.5 } }} sx={{ width: 120 }} />
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </TableContainer>
      <Typography variant="caption" sx={{ color: "text.secondary" }}>
        Horas laborables según el horario configurado. Avisos automáticos al 75 % y 90 %; al 100 % el ticket queda incumplido y se escala.
      </Typography>
    </Paper>
  );
}

function Politicas() {
  const cat = useCatalogos();
  const qc = useQueryClient();
  const avisar = useAviso();
  const q = useQuery({ queryKey: ["admin", "politicas"], queryFn: () => get<PoliticaSla[]>("/admin/sla/politicas") });
  const [f, setF] = useState<{ categoria_id: number | ""; prioridad_id: number | ""; r: number; s: number } | null>(null);
  const guardar = useMutation({
    mutationFn: (p: { categoria_id: number; prioridad_id: number; sla_respuesta_min: number; sla_resolucion_min: number; activo: boolean }) => post("/admin/sla/politicas", p),
    onSuccess: () => {
      setF(null);
      qc.invalidateQueries({ queryKey: ["admin", "politicas"] });
      avisar("Política guardada");
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const nombreCat = (id: number) => cat.data?.categorias.find((c) => c.id === id)?.nombre ?? id;
  const prio = (id: number) => cat.data?.prioridades.find((p) => p.id === id);
  return (
    <Paper sx={{ p: 2.5 }}>
      <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 1.5 }}>
        <Typography variant="h6">SLA específicos por categoría</Typography>
        <Button size="small" startIcon={<AddIcon />} onClick={() => setF({ categoria_id: "", prioridad_id: "", r: 2, s: 8 })}>
          Agregar
        </Button>
      </Stack>
      {!q.data?.length ? (
        <Typography variant="body2" sx={{ color: "text.secondary" }}>
          Sin excepciones: todas las categorías usan el SLA por prioridad.
        </Typography>
      ) : (
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Categoría</TableCell>
              <TableCell>Prioridad</TableCell>
              <TableCell>Respuesta</TableCell>
              <TableCell>Resolución</TableCell>
              <TableCell>Estado</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {q.data.map((p) => (
              <TableRow key={p.id}>
                <TableCell>{nombreCat(p.categoria_id)}</TableCell>
                <TableCell>{prio(p.prioridad_id)?.nombre}</TableCell>
                <TableCell>{h(p.sla_respuesta_min)} h</TableCell>
                <TableCell>{h(p.sla_resolucion_min)} h</TableCell>
                <TableCell>{p.activo ? <Chip size="small" color="success" label="Activa" /> : <Chip size="small" label="Inactiva" />}</TableCell>
                <TableCell align="right">
                  <Button
                    size="small"
                    onClick={() => guardar.mutate({ categoria_id: p.categoria_id, prioridad_id: p.prioridad_id, sla_respuesta_min: p.sla_respuesta_min, sla_resolucion_min: p.sla_resolucion_min, activo: !p.activo })}
                  >
                    {p.activo ? "Desactivar" : "Activar"}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      )}
      <Dialog open={!!f} onClose={() => setF(null)} fullWidth maxWidth="xs">
        <DialogTitle>SLA por categoría</DialogTitle>
        {f && (
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField select label="Categoría" value={f.categoria_id} onChange={(e) => setF({ ...f, categoria_id: Number(e.target.value) })}>
                {(cat.data?.categorias ?? []).map((c) => (
                  <MenuItem key={c.id} value={c.id}>
                    {c.nombre}
                  </MenuItem>
                ))}
              </TextField>
              <TextField select label="Prioridad" value={f.prioridad_id} onChange={(e) => setF({ ...f, prioridad_id: Number(e.target.value) })}>
                {(cat.data?.prioridades ?? []).map((p) => (
                  <MenuItem key={p.id} value={p.id}>
                    {p.nombre}
                  </MenuItem>
                ))}
              </TextField>
              <TextField type="number" label="Respuesta (h)" value={f.r} onChange={(e) => setF({ ...f, r: Number(e.target.value) })} />
              <TextField type="number" label="Resolución (h)" value={f.s} onChange={(e) => setF({ ...f, s: Number(e.target.value) })} />
            </Stack>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setF(null)}>Cancelar</Button>
          <Button
            variant="contained"
            disabled={!f?.categoria_id || !f?.prioridad_id}
            onClick={() =>
              f &&
              guardar.mutate({
                categoria_id: Number(f.categoria_id),
                prioridad_id: Number(f.prioridad_id),
                sla_respuesta_min: Math.round(f.r * 60),
                sla_resolucion_min: Math.round(f.s * 60),
                activo: true,
              })
            }
          >
            Guardar
          </Button>
        </DialogActions>
      </Dialog>
    </Paper>
  );
}

const DIAS_CORTOS = ["", "L", "M", "X", "J", "V", "S", "D"];
const aMin = (x: string) => Number(x.slice(0, 2)) * 60 + Number(x.slice(3, 5));

/** «L-V 08:00-13:00 · 14:00-17:00»: agrupa los días que tienen los mismos tramos. */
function resumenTramos(tramos: Tramo[]): string {
  const porDia = new Map<number, string>();
  [...tramos]
    .sort((a, b) => a.dia_semana - b.dia_semana || a.hora_inicio.localeCompare(b.hora_inicio))
    .forEach((t) => porDia.set(t.dia_semana, [porDia.get(t.dia_semana), `${hhmm(t.hora_inicio)}-${hhmm(t.hora_fin)}`].filter(Boolean).join(" · ")));
  const grupos: { desde: number; hasta: number; txt: string }[] = [];
  [...porDia.entries()].forEach(([d, txt]) => {
    const g = grupos[grupos.length - 1];
    if (g && g.txt === txt && g.hasta === d - 1) g.hasta = d;
    else grupos.push({ desde: d, hasta: d, txt });
  });
  return grupos.map((g) => `${DIAS_CORTOS[g.desde]}${g.hasta > g.desde ? `-${DIAS_CORTOS[g.hasta]}` : ""} ${g.txt}`).join("; ") || "Sin tramos";
}

type FormHorario = { id?: number; nombre: string; sucursal: string; es_predeterminado: boolean; zona_horaria: string; tramos: Tramo[] };
type Rapido = { entrada: string; almuerzo_desde: string; almuerzo_hasta: string; salida: string; dias: number[] };

/** Horarios por sucursal y turno de almuerzo: el SLA de cada ticket corre con el horario de quien lo atiende. */
function HorariosSucursal() {
  const qc = useQueryClient();
  const avisar = useAviso();
  const q = useQuery({ queryKey: ["admin", "horarios"], queryFn: () => get<Horario[]>("/admin/sla/horarios") });
  const suc = useQuery({ queryKey: ["admin", "sucursales"], queryFn: () => get<string[]>("/admin/sla/sucursales") });
  const [f, setF] = useState<FormHorario | null>(null);
  const [rap, setRap] = useState<Rapido>({ entrada: "08:00", almuerzo_desde: "13:00", almuerzo_hasta: "14:00", salida: "17:00", dias: [1, 2, 3, 4, 5] });
  const [quitar, setQuitar] = useState<Horario | null>(null);
  const refrescar = () => {
    qc.invalidateQueries({ queryKey: ["admin", "horarios"] });
    qc.invalidateQueries({ queryKey: ["admin", "horario"] });
  };
  const guardar = useMutation({
    mutationFn: (x: FormHorario) => {
      const body = { nombre: x.nombre, sucursal: x.sucursal || null, es_predeterminado: x.es_predeterminado, zona_horaria: x.zona_horaria, tramos: x.tramos };
      return x.id ? put(`/admin/sla/horarios/${x.id}`, body) : post("/admin/sla/horarios", body);
    },
    onSuccess: () => {
      setF(null);
      refrescar();
      avisar("Horario guardado. Aplica desde ahora a los tickets de quienes trabajan con él.");
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const borrar = useMutation({
    mutationFn: (id: number) => del(`/admin/sla/horarios/${id}`),
    onSuccess: () => {
      setQuitar(null);
      refrescar();
      avisar("Horario quitado");
    },
    onError: (e) => {
      setQuitar(null);
      avisar(mensajeError(e), "error");
    },
  });
  const aplicarRapido = () => {
    if (!f) return;
    const { entrada, almuerzo_desde, almuerzo_hasta, salida, dias } = rap;
    const conAlmuerzo = !!almuerzo_desde && !!almuerzo_hasta;
    const tramosDia = conAlmuerzo
      ? [{ hora_inicio: entrada, hora_fin: almuerzo_desde }, { hora_inicio: almuerzo_hasta, hora_fin: salida }]
      : [{ hora_inicio: entrada, hora_fin: salida }];
    setF({ ...f, tramos: [...f.tramos.filter((t) => !dias.includes(t.dia_semana)), ...dias.flatMap((d) => tramosDia.map((t) => ({ dia_semana: d, ...t })))] });
  };
  const setTramo = (i: number, cambio: Partial<Tramo>) => f && setF({ ...f, tramos: f.tramos.map((x, j) => (j === i ? { ...x, ...cambio } : x)) });
  const totalMin = (tr: Tramo[]) => tr.reduce((acc, t) => acc + Math.max(0, aMin(hhmm(t.hora_fin)) - aMin(hhmm(t.hora_inicio))), 0);
  const abrir = (x?: Horario) =>
    setF(
      x
        ? { id: x.id, nombre: x.nombre, sucursal: x.sucursal ?? "", es_predeterminado: !!x.es_predeterminado, zona_horaria: x.zona_horaria,
            tramos: x.tramos.map((t) => ({ ...t, hora_inicio: hhmm(t.hora_inicio), hora_fin: hhmm(t.hora_fin) })) }
        : { nombre: "", sucursal: "", es_predeterminado: false, zona_horaria: "America/Guayaquil", tramos: [] },
    );
  if (q.isLoading) return <Cargando alto={120} />;
  const errorTramo = f?.tramos.some((t) => !t.hora_inicio || !t.hora_fin || t.hora_fin <= t.hora_inicio);
  return (
    <Paper sx={{ p: 2.5 }}>
      <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 1.5 }}>
        <Box>
          <Typography variant="h6">Horarios por sucursal</Typography>
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            Jornada y almuerzo de cada sucursal o turno. Se asignan a cada persona en Administración › Usuarios.
          </Typography>
        </Box>
        <Button size="small" startIcon={<AddIcon />} onClick={() => abrir()}>
          Horario
        </Button>
      </Stack>
      <Stack spacing={1}>
        {(q.data ?? []).map((x) => (
          <Paper key={x.id} variant="outlined" sx={{ p: 1.5 }}>
            <Stack direction="row" spacing={1} sx={{ alignItems: "center" }}>
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <Stack direction="row" spacing={1} sx={{ alignItems: "center", flexWrap: "wrap" }}>
                  <Typography sx={{ fontWeight: 600 }}>{x.nombre}</Typography>
                  {x.sucursal && <Chip size="small" label={x.sucursal} color="primary" variant="outlined" />}
                  {x.es_predeterminado && <Chip size="small" label="Predeterminado" color="success" variant="outlined" />}
                </Stack>
                <Typography variant="body2" sx={{ color: "text.secondary" }}>
                  {resumenTramos(x.tramos)} · {h(totalMin(x.tramos))} h/semana
                </Typography>
                <Typography variant="caption" sx={{ color: "text.secondary" }}>
                  {x.es_predeterminado ? "Para quien no tiene horario asignado" : `${x.usuarios ?? 0} persona(s)`}
                </Typography>
              </Box>
              <Button size="small" onClick={() => abrir(x)}>
                Editar
              </Button>
              {!x.es_predeterminado && (
                <IconButton size="small" onClick={() => setQuitar(x)} aria-label="Quitar horario">
                  <DeleteIcon fontSize="small" />
                </IconButton>
              )}
            </Stack>
          </Paper>
        ))}
      </Stack>
      <Alert severity="info" sx={{ mt: 1.5 }}>
        El SLA de cada ticket corre con el horario de quien lo atiende, así su almuerzo no le cuenta. Mientras el ticket no tiene responsable, usa el
        del solicitante; quien no tiene horario asignado usa el predeterminado.
      </Alert>

      <Dialog open={!!f} onClose={() => setF(null)} fullWidth maxWidth="sm">
        <DialogTitle>{f?.id ? "Editar horario" : "Nuevo horario"}</DialogTitle>
        {f && (
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField label="Nombre" value={f.nombre} onChange={(e) => setF({ ...f, nombre: e.target.value })} placeholder="Quito turno 1 (almuerzo 12:30-13:30)" required />
              <Stack direction={{ xs: "column", sm: "row" }} spacing={2}>
                <TextField select fullWidth label="Sucursal" value={f.sucursal} onChange={(e) => setF({ ...f, sucursal: e.target.value })}
                  helperText="Los feriados de esa sucursal le aplican">
                  <MenuItem value="">Todas</MenuItem>
                  {(suc.data ?? []).map((x) => (
                    <MenuItem key={x} value={x}>
                      {x}
                    </MenuItem>
                  ))}
                </TextField>
                <FormControlLabel
                  sx={{ minWidth: 200 }}
                  control={<Checkbox checked={f.es_predeterminado} disabled={!!q.data?.find((x) => x.id === f.id)?.es_predeterminado}
                    onChange={(e) => setF({ ...f, es_predeterminado: e.target.checked })} />}
                  label="Predeterminado"
                />
              </Stack>
              <Paper variant="outlined" sx={{ p: 1.5 }}>
                <Typography variant="subtitle2" sx={{ mb: 1 }}>
                  Llenado rápido
                </Typography>
                <Box sx={{ display: "grid", gap: 1, gridTemplateColumns: { xs: "1fr 1fr", sm: "repeat(4, 1fr)" } }}>
                  {([["entrada", "Entrada"], ["almuerzo_desde", "Almuerzo desde"], ["almuerzo_hasta", "Almuerzo hasta"], ["salida", "Salida"]] as const).map(([k, etq]) => (
                    <TextField key={k} type="time" size="small" label={etq} value={rap[k]} onChange={(e) => setRap({ ...rap, [k]: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
                  ))}
                </Box>
                <Stack direction="row" spacing={0.5} sx={{ mt: 1, alignItems: "center", flexWrap: "wrap" }}>
                  {DIAS.slice(1).map((d, k) => (
                    <Chip key={d} size="small" label={d.slice(0, 3)} color={rap.dias.includes(k + 1) ? "primary" : "default"}
                      onClick={() => setRap({ ...rap, dias: rap.dias.includes(k + 1) ? rap.dias.filter((x) => x !== k + 1) : [...rap.dias, k + 1] })} />
                  ))}
                  <Box sx={{ flex: 1 }} />
                  <Button size="small" variant="outlined" onClick={aplicarRapido} disabled={!rap.entrada || !rap.salida || !rap.dias.length}>
                    Aplicar a los días marcados
                  </Button>
                </Stack>
                <Typography variant="caption" sx={{ color: "text.secondary" }}>
                  Deje el almuerzo vacío si la jornada es corrida.
                </Typography>
              </Paper>
              <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center" }}>
                <Typography variant="subtitle2">
                  Tramos laborables · {h(totalMin(f.tramos))} h/semana
                </Typography>
                <Button size="small" startIcon={<AddIcon />} onClick={() => setF({ ...f, tramos: [...f.tramos, { dia_semana: 1, hora_inicio: "08:30", hora_fin: "13:00" }] })}>
                  Tramo
                </Button>
              </Stack>
              <Stack spacing={1}>
                {f.tramos
                  .map((t, i) => ({ t, i }))
                  .sort((a, b) => a.t.dia_semana - b.t.dia_semana || a.t.hora_inicio.localeCompare(b.t.hora_inicio))
                  .map(({ t, i }) => (
                    <Stack key={i} direction="row" spacing={1} sx={{ alignItems: "center" }}>
                      <TextField select size="small" value={t.dia_semana} onChange={(e) => setTramo(i, { dia_semana: Number(e.target.value) })} sx={{ width: 130 }}>
                        {DIAS.slice(1).map((d, k) => (
                          <MenuItem key={d} value={k + 1}>
                            {d}
                          </MenuItem>
                        ))}
                      </TextField>
                      <TextField type="time" size="small" value={t.hora_inicio} onChange={(e) => setTramo(i, { hora_inicio: e.target.value })} sx={{ width: 130 }} />
                      <Typography>a</Typography>
                      <TextField type="time" size="small" value={t.hora_fin} onChange={(e) => setTramo(i, { hora_fin: e.target.value })} sx={{ width: 130 }}
                        error={!!t.hora_fin && t.hora_fin <= t.hora_inicio} />
                      <IconButton size="small" onClick={() => setF({ ...f, tramos: f.tramos.filter((_, j) => j !== i) })} aria-label="Quitar tramo">
                        <DeleteIcon fontSize="small" />
                      </IconButton>
                    </Stack>
                  ))}
                {!f.tramos.length && (
                  <Typography variant="body2" sx={{ color: "text.secondary" }}>
                    Use el llenado rápido o agregue tramos.
                  </Typography>
                )}
              </Stack>
            </Stack>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setF(null)}>Cancelar</Button>
          <Button variant="contained" disabled={!f?.nombre.trim() || !f?.tramos.length || errorTramo || guardar.isPending} onClick={() => f && guardar.mutate(f)}>
            Guardar
          </Button>
        </DialogActions>
      </Dialog>

      <Dialog open={!!quitar} onClose={() => setQuitar(null)} maxWidth="xs">
        <DialogTitle>¿Quitar el horario?</DialogTitle>
        <DialogContent>
          <Typography>
            «{quitar?.nombre}» dejará de estar disponible. Los tickets que ya lo usan conservan su cálculo.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setQuitar(null)}>Cancelar</Button>
          <Button color="error" variant="contained" disabled={borrar.isPending} onClick={() => quitar && borrar.mutate(quitar.id)}>
            Quitar
          </Button>
        </DialogActions>
      </Dialog>
    </Paper>
  );
}

function Calendario() {
  const qc = useQueryClient();
  const avisar = useAviso();
  const q = useQuery({ queryKey: ["admin", "calendario"], queryFn: () => get<ExcepcionCalendario[]>("/admin/sla/calendario") });
  const suc = useQuery({ queryKey: ["admin", "sucursales"], queryFn: () => get<string[]>("/admin/sla/sucursales") });
  const [f, setF] = useState<{ fecha: string; tipo: "FERIADO" | "HORARIO_ESPECIAL"; hora_inicio: string; hora_fin: string; descripcion: string; sucursal: string } | null>(null);
  const crear = useMutation({
    mutationFn: () =>
      post("/admin/sla/calendario", {
        ...f,
        hora_inicio: f?.tipo === "HORARIO_ESPECIAL" ? f.hora_inicio : null,
        hora_fin: f?.tipo === "HORARIO_ESPECIAL" ? f.hora_fin : null,
        sucursal: f?.sucursal || null,
      }),
    onSuccess: () => {
      setF(null);
      qc.invalidateQueries({ queryKey: ["admin", "calendario"] });
      avisar("Fecha registrada");
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const borrar = useMutation({
    mutationFn: (id: number) => del(`/admin/sla/calendario/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["admin", "calendario"] }),
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  return (
    <Paper sx={{ p: 2.5 }}>
      <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 1.5 }}>
        <Typography variant="h6">Feriados y jornadas especiales</Typography>
        <Button size="small" startIcon={<AddIcon />} onClick={() => setF({ fecha: "", tipo: "FERIADO", hora_inicio: "08:30", hora_fin: "13:00", descripcion: "", sucursal: "" })}>
          Agregar fecha
        </Button>
      </Stack>
      <Alert severity="info" sx={{ mb: 1.5 }}>
        Los feriados nacionales cargados son referenciales; confírmelos con el decreto ejecutivo de cada año.
      </Alert>
      <TableContainer sx={{ maxHeight: 420 }}>
        <Table size="small" stickyHeader>
          <TableHead>
            <TableRow>
              <TableCell>Fecha</TableCell>
              <TableCell>Tipo</TableCell>
              <TableCell>Horario</TableCell>
              <TableCell>Sucursal</TableCell>
              <TableCell>Descripción</TableCell>
              <TableCell />
            </TableRow>
          </TableHead>
          <TableBody>
            {q.data?.map((x) => (
              <TableRow key={x.id} hover>
                <TableCell sx={{ whiteSpace: "nowrap" }}>{fecha(`${x.fecha}T12:00:00Z`)}</TableCell>
                <TableCell>
                  <Chip size="small" label={x.tipo === "FERIADO" ? "Feriado" : "Jornada especial"} color={x.tipo === "FERIADO" ? "error" : "warning"} variant="outlined" />
                </TableCell>
                <TableCell>{x.hora_inicio ? `${hhmm(x.hora_inicio)} – ${hhmm(x.hora_fin ?? "")}` : "—"}</TableCell>
                <TableCell>{x.sucursal ?? "Todas"}</TableCell>
                <TableCell>{x.descripcion}</TableCell>
                <TableCell align="right">
                  <IconButton size="small" onClick={() => borrar.mutate(x.id)} aria-label="Eliminar">
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </TableContainer>
      <Dialog open={!!f} onClose={() => setF(null)} fullWidth maxWidth="xs">
        <DialogTitle>Nueva fecha</DialogTitle>
        {f && (
          <DialogContent>
            <Stack spacing={2} sx={{ mt: 1 }}>
              <TextField type="date" label="Fecha" value={f.fecha} onChange={(e) => setF({ ...f, fecha: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} />
              <TextField select label="Tipo" value={f.tipo} onChange={(e) => setF({ ...f, tipo: e.target.value as "FERIADO" | "HORARIO_ESPECIAL" })}>
                <MenuItem value="FERIADO">Feriado (no laborable)</MenuItem>
                <MenuItem value="HORARIO_ESPECIAL">Jornada especial (horario reducido)</MenuItem>
              </TextField>
              {f.tipo === "HORARIO_ESPECIAL" && (
                <Stack direction="row" spacing={1}>
                  <TextField type="time" label="Desde" value={f.hora_inicio} onChange={(e) => setF({ ...f, hora_inicio: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} fullWidth />
                  <TextField type="time" label="Hasta" value={f.hora_fin} onChange={(e) => setF({ ...f, hora_fin: e.target.value })} slotProps={{ inputLabel: { shrink: true } }} fullWidth />
                </Stack>
              )}
              <TextField select label="Sucursal" value={f.sucursal} onChange={(e) => setF({ ...f, sucursal: e.target.value })}
                helperText="Por ejemplo, la fundación de Guayaquil o de Quito solo es feriado en esa ciudad">
                <MenuItem value="">Todas las sucursales</MenuItem>
                {(suc.data ?? []).map((x) => (
                  <MenuItem key={x} value={x}>
                    {x}
                  </MenuItem>
                ))}
              </TextField>
              <TextField label="Descripción" value={f.descripcion} onChange={(e) => setF({ ...f, descripcion: e.target.value })} />
            </Stack>
          </DialogContent>
        )}
        <DialogActions>
          <Button onClick={() => setF(null)}>Cancelar</Button>
          <Button variant="contained" disabled={!f?.fecha || !f?.descripcion || crear.isPending} onClick={() => crear.mutate()}>
            Guardar
          </Button>
        </DialogActions>
      </Dialog>
    </Paper>
  );
}

const CLAVES_ALERTAS = {
  modo: "sla.avisar_por",
  previo1: "sla.aviso_previo_1_min",
  previo2: "sla.aviso_previo_2_min",
  respuesta: "sla.aviso_respuesta_min",
  resumen: "sla.resumen_diario_hora",
  umbral1: "sla.umbral_aviso_1",
  umbral2: "sla.umbral_aviso_2",
} as const;

/** Avisos antes de vencer (por tiempo laborable restante o por porcentaje) y resumen diario por correo. */
function AlertasSla() {
  const qc = useQueryClient();
  const avisar = useAviso();
  const q = useQuery({ queryKey: ["admin", "alertas-sla"], queryFn: () => get<Record<string, string>>("/admin/sla/alertas") });
  const [v, setV] = useState<Record<string, string>>({});
  useEffect(() => {
    if (q.data) setV(q.data);
  }, [q.data]);
  const set = (k: string, x: string) => setV((a) => ({ ...a, [k]: x }));
  const guardar = useMutation({
    mutationFn: () => put("/admin/sla/alertas", { valores: v }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["admin", "alertas-sla"] });
      avisar("Alertas guardadas");
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  if (q.isLoading) return <Cargando alto={120} />;
  const porTiempo = (v[CLAVES_ALERTAS.modo] || "tiempo") === "tiempo";
  const resumenActivo = !!v[CLAVES_ALERTAS.resumen];
  const min = (k: string, etiqueta: string, ayuda: string) => (
    <TextField
      type="number"
      label={etiqueta}
      value={v[k] ?? ""}
      onChange={(e) => set(k, e.target.value)}
      helperText={ayuda}
      slotProps={{ input: { endAdornment: <InputAdornment position="end">min</InputAdornment> }, htmlInput: { min: 1 } }}
    />
  );
  return (
    <Paper sx={{ p: 2.5 }}>
      <Stack direction="row" sx={{ justifyContent: "space-between", alignItems: "center", mb: 1 }}>
        <Box>
          <Typography variant="h6">Alertas antes de vencer</Typography>
          <Typography variant="caption" sx={{ color: "text.secondary" }}>
            Avisos al responsable (y en el 2.º, también al supervisor) por la campana y por correo
          </Typography>
        </Box>
        <Button variant="contained" size="small" disabled={guardar.isPending} onClick={() => guardar.mutate()}>
          Guardar
        </Button>
      </Stack>
      <RadioGroup row value={porTiempo ? "tiempo" : "porcentaje"} onChange={(e) => set(CLAVES_ALERTAS.modo, e.target.value)} sx={{ mb: 1 }}>
        <FormControlLabel value="tiempo" control={<Radio size="small" />} label="Por tiempo que falta (recomendado)" />
        <FormControlLabel value="porcentaje" control={<Radio size="small" />} label="Por porcentaje consumido" />
      </RadioGroup>
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", sm: "1fr 1fr" } }}>
        {porTiempo ? (
          <>
            {min(CLAVES_ALERTAS.previo1, "1.er aviso", "Al responsable, cuando falte este tiempo laborable")}
            {min(CLAVES_ALERTAS.previo2, "2.º aviso (urgente)", "Responsable, supervisor y coordinadores")}
          </>
        ) : (
          <>
            <TextField type="number" label="1.er aviso al" value={v[CLAVES_ALERTAS.umbral1] ?? ""} onChange={(e) => set(CLAVES_ALERTAS.umbral1, e.target.value)} slotProps={{ input: { endAdornment: <InputAdornment position="end">%</InputAdornment> } }} />
            <TextField type="number" label="2.º aviso al" value={v[CLAVES_ALERTAS.umbral2] ?? ""} onChange={(e) => set(CLAVES_ALERTAS.umbral2, e.target.value)} slotProps={{ input: { endAdornment: <InputAdornment position="end">%</InputAdornment> } }} />
          </>
        )}
        {min(CLAVES_ALERTAS.respuesta, "Aviso de 1.ª respuesta", "Si nadie ha respondido y falta este tiempo")}
        <TextField
          type="time"
          label="Resumen diario por correo"
          value={v[CLAVES_ALERTAS.resumen] ?? ""}
          onChange={(e) => set(CLAVES_ALERTAS.resumen, e.target.value)}
          helperText={resumenActivo ? "Cada día laborable: a cada responsable, lo que le vence hoy" : "Desactivado"}
          slotProps={{ inputLabel: { shrink: true } }}
        />
      </Box>
      <Stack direction="row" spacing={1} sx={{ mt: 1 }}>
        {resumenActivo ? (
          <Button size="small" onClick={() => set(CLAVES_ALERTAS.resumen, "")}>
            Desactivar resumen diario
          </Button>
        ) : (
          <Button size="small" onClick={() => set(CLAVES_ALERTAS.resumen, "08:30")}>
            Activar resumen diario (08:30)
          </Button>
        )}
      </Stack>
      <Alert severity="info" sx={{ mt: 1.5 }}>
        El tiempo se cuenta en horario laboral: un aviso de «2 h antes» el viernes a las 16:30 se envía el viernes, aunque el ticket venza el lunes.
      </Alert>
    </Paper>
  );
}

export default function Sla() {
  return (
    <>
      <Encabezado titulo="SLA y calendario" subtitulo="Tiempos de atención, horario laboral y días no laborables que usa el motor de SLA" />
      <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: { xs: "1fr", lg: "1fr 1fr" }, alignItems: "start" }}>
        <Stack spacing={2}>
          <Prioridades />
          <Politicas />
        </Stack>
        <Stack spacing={2}>
          <AlertasSla />
          <HorariosSucursal />
          <Calendario />
        </Stack>
      </Box>
    </>
  );
}
