import { Alert, Box, Button, Paper, Stack, Typography } from "@mui/material";
import NotificationsActiveIcon from "@mui/icons-material/NotificationsActiveOutlined";
import CheckCircleIcon from "@mui/icons-material/CheckCircle";
import ScheduleIcon from "@mui/icons-material/Schedule";
import type { RecordatoriosPendiente } from "../api/tercera";
import { fechaHora } from "../utils/formato";
import { TituloTarjeta } from "./TituloTarjeta";

/** Para el responsable: estado de los recordatorios automáticos al solicitante (Pendiente Cliente). */
export function PanelRecordatorios({ r, puedeGestionar, enviando, onEnviar, onCerrar }: {
  r: RecordatoriosPendiente; puedeGestionar: boolean; enviando: boolean; onEnviar: () => void; onCerrar: () => void;
}) {
  const hechos = r.enviados.length;
  const vencido = !!r.limite_cierre && new Date(r.limite_cierre) <= new Date();
  const listoParaCerrar = r.sin_respuesta || vencido;
  return (
    <Paper sx={{ p: 2.5, borderLeft: "4px solid", borderColor: listoParaCerrar ? "warning.main" : "primary.main" }}>
      <TituloTarjeta icono={<NotificationsActiveIcon />} titulo="Esperando respuesta del solicitante" mb={0.5} />
      <Typography variant="body2" color="text.secondary" sx={{ mb: 1.5 }}>
        En Pendiente Cliente desde {fechaHora(r.desde)} · el SLA está en pausa. La Mesa le envía {r.total} recordatorios, uno cada {r.dias} días
        laborables, por la campana y por correo. El ticket no se cierra solo.
      </Typography>
      <Stack direction={{ xs: "column", sm: "row" }} sx={{ gap: 1.5, mb: 1.5 }}>
        {Array.from({ length: r.total }, (_, i) => {
          const e = r.enviados[i];
          const siguiente = !e && i === hechos;
          const ultimo = i === r.total - 1;
          return (
            <Box key={i} sx={{ flex: 1, p: 1.25, borderRadius: 2, border: "1px solid", borderColor: e ? "success.light" : siguiente ? "primary.light" : "divider",
              bgcolor: e ? "rgba(46,125,50,0.06)" : "transparent" }}>
              <Stack direction="row" sx={{ alignItems: "center", gap: 0.75 }}>
                {e ? <CheckCircleIcon color="success" fontSize="small" /> : <ScheduleIcon color={siguiente ? "primary" : "disabled"} fontSize="small" />}
                <Typography variant="body2" sx={{ fontWeight: 700 }}>Recordatorio {i + 1}{ultimo ? " · aviso de cierre" : ""}</Typography>
              </Stack>
              <Typography variant="caption" color="text.secondary">
                {e ? `Enviado ${fechaHora(e.fecha)}${e.manual ? " (a mano)" : ""}` : siguiente && r.proximo ? `Programado ${fechaHora(r.proximo)}` : "Pendiente"}
              </Typography>
            </Box>
          );
        })}
      </Stack>
      {listoParaCerrar ? (
        <Alert severity="warning" action={puedeGestionar && <Button color="inherit" variant="outlined" size="small" onClick={onCerrar} sx={{ whiteSpace: "nowrap" }}>Cerrar ticket</Button>}>
          El solicitante no respondió a los {r.total} recordatorios. Ya puede proceder con el cierre por falta de respuesta.
        </Alert>
      ) : hechos >= r.total && r.limite_cierre ? (
        <Alert severity="info">
          Se envió el último recordatorio con el aviso de cierre. Si no responde hasta el {fechaHora(r.limite_cierre)}, podrá cerrar el ticket.
        </Alert>
      ) : (
        puedeGestionar && (
          <Button size="small" variant="outlined" startIcon={<NotificationsActiveIcon />} disabled={enviando} onClick={onEnviar}>
            Enviar recordatorio {hechos + 1} ahora
          </Button>
        )
      )}
    </Paper>
  );
}

/** Para el solicitante: el aviso que ya ve en el ticket, con el recordatorio en curso. */
export function AvisoRecordatorioSolicitante({ r }: { r: RecordatoriosPendiente }) {
  const hechos = r.enviados.length;
  if (hechos >= r.total && r.limite_cierre) {
    return (
      <Alert severity="warning" sx={{ mb: 1.5 }}>
        <b>Último recordatorio:</b> el equipo espera su respuesta. Si no comenta hasta el {fechaHora(r.limite_cierre)}, el responsable procederá
        con el cierre del ticket. Al comentar, el ticket vuelve a atención.
      </Alert>
    );
  }
  return (
    <Alert severity="info" sx={{ mb: 1.5 }}>
      El equipo espera su respuesta{hechos ? ` (recordatorio ${hechos} de ${r.total})` : ""}. Al comentar, el ticket vuelve a atención y el SLA se reanuda.
    </Alert>
  );
}
