import { useState } from "react";
import { useMutation } from "@tanstack/react-query";
import { Box, Button, Checkbox, IconButton, LinearProgress, MenuItem, Paper, TextField, Tooltip, Typography } from "@mui/material";
import ChecklistIcon from "@mui/icons-material/Checklist";
import AddIcon from "@mui/icons-material/Add";
import DeleteIcon from "@mui/icons-material/DeleteOutlined";
import { useCatalogos } from "../../api/hooks";
import { useAuth } from "../../auth/AuthContext";
import { useBorrador } from "../../utils/borradores";
import { Stack } from "../../components/Pila";
import { del, post } from "../../api/client";
import type { ServicioTicket } from "../../api/cuarta";
import { mensajeError, useAviso } from "../../components/Aviso";
import { TituloTarjeta } from "../../components/TituloTarjeta";
import { fechaHora } from "../../utils/formato";

/**
 * Subtareas del ticket: las que crea un servicio del catálogo (mejora 26) y las que agrega a mano el responsable,
 * p. ej. una por licencia de un mismo requerimiento. El ticket sigue siendo uno solo, con un solo SLA.
 */
export default function PanelTareas({ ticketId, s, onCambio, puedeOrganizar, responsableTicketId }: {
  ticketId: number; s: ServicioTicket | null; onCambio: () => void; puedeOrganizar: boolean; responsableTicketId?: number | null;
}) {
  const avisar = useAviso();
  const { usuario } = useAuth();
  const cat = useCatalogos();
  const [nueva, setNueva, descartarNueva] = useBorrador(usuario?.id, `ticket.${ticketId}.subtarea`, "");
  const [quien, setQuien] = useState<number | "">("");
  const tareas = s?.tareas ?? [];
  const agregar = useMutation({
    mutationFn: () => post(`/servicios/tickets/${ticketId}/tareas`, { titulo: nueva.trim(), responsable_id: quien || null }),
    onSuccess: () => {
      descartarNueva();
      setQuien("");
      onCambio();
    },
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const quitar = useMutation({
    mutationFn: (id: number) => del(`/servicios/tickets/${ticketId}/tareas/${id}`),
    onSuccess: onCambio,
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const marcar = useMutation({
    mutationFn: ({ id, lista }: { id: number; lista: boolean }) => post(`/servicios/tickets/${ticketId}/tareas/${id}`, { lista }),
    onSuccess: onCambio,
    onError: (e) => avisar(mensajeError(e), "error"),
  });
  const listas = tareas.filter((x) => x.estado === "LISTA").length;
  return (
    <Paper sx={{ p: 2.5 }}>
      <TituloTarjeta icono={<ChecklistIcon />} titulo={s?.servicio ? "Tareas del servicio" : "Subtareas"} mb={0.5} />
      {s?.servicio && (
        <Typography variant="caption" color="text.secondary" sx={{ display: "block", mb: 1 }}>
          {s.servicio} · plazo {s.plazo}
        </Typography>
      )}
      {!tareas.length && puedeOrganizar && (
        <Typography variant="body2" color="text.secondary" sx={{ mb: 1 }}>
          Divida el requerimiento en partes sin crear más tickets (por ejemplo, una subtarea por licencia). Cada parte se marca al terminarla.
        </Typography>
      )}
      {tareas.length > 0 && (
        <>
          <Stack direction="row" alignItems="center" sx={{ gap: 1, mb: 1 }}>
            <LinearProgress variant="determinate" value={(100 * listas) / tareas.length} sx={{ flexGrow: 1, height: 6, borderRadius: 3 }} />
            <Typography variant="caption" color="text.secondary">{listas} de {tareas.length} listas</Typography>
          </Stack>
          {tareas.map((x) => (
            <Stack key={x.id} direction="row" alignItems="flex-start" sx={{ gap: 0.5, py: 0.5, borderTop: "1px solid", borderColor: "divider" }}>
              <Checkbox size="small" checked={x.estado === "LISTA"} disabled={!x.puede_marcar || marcar.isPending}
                onChange={(e) => marcar.mutate({ id: x.id, lista: e.target.checked })} sx={{ mt: -0.5 }}
                slotProps={{ input: { "aria-label": `Marcar «${x.titulo}» como lista` } }} />
              <Box sx={{ minWidth: 0, flexGrow: 1 }}>
                <Typography variant="body2" sx={{ textDecoration: x.estado === "LISTA" ? "line-through" : undefined,
                  color: x.estado === "LISTA" ? "text.secondary" : "text.primary" }}>{x.titulo}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {x.responsable ?? "Sin responsable"}{x.fecha_completada ? ` · lista ${fechaHora(x.fecha_completada)}` : ""}
                </Typography>
              </Box>
              {puedeOrganizar && x.estado !== "LISTA" && (
                <Tooltip title="Quitar subtarea">
                  <IconButton size="small" onClick={() => quitar.mutate(x.id)} disabled={quitar.isPending} aria-label={`Quitar «${x.titulo}»`}>
                    <DeleteIcon fontSize="small" />
                  </IconButton>
                </Tooltip>
              )}
            </Stack>
          ))}
        </>
      )}
      {puedeOrganizar && (
        <Stack direction={{ xs: "column", sm: "row" }} sx={{ gap: 1, mt: 1.5, alignItems: { sm: "center" } }}>
          <TextField size="small" fullWidth label="Nueva subtarea" placeholder="Ej.: Licencia 3 – ARCSA, partida 3004.90" value={nueva}
            onChange={(e) => setNueva(e.target.value)} slotProps={{ htmlInput: { maxLength: 200 } }}
            onKeyDown={(e) => { if (e.key === "Enter" && nueva.trim().length >= 3) agregar.mutate(); }} />
          <TextField size="small" select label="Responsable" value={quien} onChange={(e) => setQuien(e.target.value === "" ? "" : Number(e.target.value))} sx={{ minWidth: 200 }}>
            <MenuItem value="">{responsableTicketId ? "El del ticket" : "Sin responsable"}</MenuItem>
            {(cat.data?.responsables ?? []).map((r) => <MenuItem key={r.id} value={r.id}>{r.nombre}</MenuItem>)}
          </TextField>
          <Button variant="outlined" startIcon={<AddIcon />} disabled={nueva.trim().length < 3 || agregar.isPending} onClick={() => agregar.mutate()} sx={{ whiteSpace: "nowrap" }}>
            Agregar
          </Button>
        </Stack>
      )}
      {s && s.respuestas.length > 0 && (
        <Box sx={{ mt: 1.5, pt: 1.5, borderTop: "1px solid", borderColor: "divider" }}>
          {s.respuestas.filter((r) => r.clave !== "observaciones").map((r) => (
            <Stack key={r.clave} direction="row" sx={{ gap: 1, py: 0.25 }}>
              <Typography variant="caption" color="text.secondary" sx={{ width: 110, flexShrink: 0 }}>{r.etiqueta}</Typography>
              <Typography variant="caption" sx={{ fontWeight: 600 }}>{r.valor}</Typography>
            </Stack>
          ))}
        </Box>
      )}
    </Paper>
  );
}
