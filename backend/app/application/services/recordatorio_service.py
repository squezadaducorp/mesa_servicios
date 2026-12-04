"""Recordatorios al solicitante mientras el ticket está en «Pendiente Cliente».

- El worker envía hasta ``pendiente.recordatorios`` recordatorios (3 por defecto), uno cada
  ``pendiente.dias_recordatorio`` días laborables (2 por defecto), por la campana de la Mesa y por correo.
- El último avisa que, si no hay respuesta, el responsable procederá con el cierre del ticket.
- El sistema NO cierra el ticket: cuando pasa el plazo del último recordatorio sin respuesta, avisa al responsable
  para que lo cierre él (botón «Cerrar por falta de respuesta»).
- Cualquier comentario del solicitante (web, correo o enlace de seguimiento) devuelve el ticket a En Proceso y
  reinicia la cuenta. No necesita migración: los recordatorios se guardan en el Historial del ticket.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.application.errores import Contexto, ReglaNegocio
from app.core.security import utcnow
from app.domain.enums import Estado
from app.infrastructure.db import models as m
from app.infrastructure.repositories.repositorios import CatalogoRepository

CONFIG = {
    "pendiente.recordatorios": ("3", "Recordatorios al solicitante cuando el ticket está en Pendiente Cliente (0 = ninguno)"),
    "pendiente.dias_recordatorio": ("2", "Días laborables entre cada recordatorio de Pendiente Cliente"),
}
ACCION = "RECORDATORIO"
SIN_RESPUESTA = "SIN_RESPUESTA"

_PIE = ('<p style="margin:16px 0"><a href="{url}" style="background:#1367AC;color:#fff;padding:10px 18px;border-radius:6px;'
        'text-decoration:none;font-weight:600">Responder en la Mesa de Servicios</a></p>'
        '<p style="color:#5b6577;font-size:13px">También puede responder a este correo. Al recibir su respuesta, el ticket vuelve a atención.</p>')
PLANTILLAS = {
    "RECORDATORIO_PENDIENTE": (
        "[{numero}] Recordatorio {n} de {total}: necesitamos su respuesta",
        "<p>Estimado/a {destinatario}:</p>"
        "<p>Su ticket <b>{numero} · {asunto}</b> está en espera de su respuesta desde el {desde}.</p>"
        '<p style="background:#F4F6FA;border-left:4px solid #1367AC;padding:10px 14px"><b>Lo que necesitamos:</b><br>{motivo}</p>'
        "<p>Este es el recordatorio <b>{n} de {total}</b>.</p>" + _PIE,
    ),
    "RECORDATORIO_FINAL": (
        "[{numero}] Último recordatorio: el ticket se cerrará si no recibimos su respuesta",
        "<p>Estimado/a {destinatario}:</p>"
        "<p>Su ticket <b>{numero} · {asunto}</b> sigue esperando su respuesta desde el {desde}.</p>"
        '<p style="background:#F4F6FA;border-left:4px solid #1367AC;padding:10px 14px"><b>Lo que necesitamos:</b><br>{motivo}</p>'
        '<p style="background:#FFF4E5;border-left:4px solid #ED6C02;padding:10px 14px">Este es el <b>último recordatorio ({n} de {total})</b>. '
        "Si no recibimos su respuesta o un comentario hasta el <b>{limite}</b>, el responsable procederá con el "
        "<b>cierre del ticket</b>. Si luego lo necesita, puede reabrirlo o crear uno nuevo.</p>" + _PIE,
    ),
}


def _iso(v: datetime | None) -> str | None:
    return v.isoformat() + "Z" if v else None   # fechas en UTC sin zona en la base


class RecordatorioService:
    def __init__(self, session: Session):
        self.session = session

    # ------------------------------------------------------------ configuración
    def asegurar(self) -> None:
        """Crea los parámetros y plantillas que falten (se editan en Administración)."""
        guardada = CatalogoRepository(self.session).configuracion()
        for clave, (valor, desc) in CONFIG.items():
            if clave not in guardada:
                self.session.add(m.Configuracion(clave=clave, valor=valor, descripcion=desc, fecha_actualizacion=utcnow()))
        for codigo, (asunto, cuerpo) in PLANTILLAS.items():
            if self.session.get(m.PlantillaCorreo, codigo) is None:
                self.session.add(m.PlantillaCorreo(codigo=codigo, asunto=asunto, cuerpo_html=cuerpo, activo=True))
        self.session.flush()

    def _parametros(self) -> tuple[int, int]:
        c = CatalogoRepository(self.session).configuracion()
        try:
            total = max(0, int(c.get("pendiente.recordatorios", CONFIG["pendiente.recordatorios"][0])))
            dias = max(1, int(c.get("pendiente.dias_recordatorio", CONFIG["pendiente.dias_recordatorio"][0])))
        except ValueError:
            total, dias = 3, 2
        return total, dias

    # ------------------------------------------------------------ estado
    def _inicio(self, t: m.Ticket) -> m.TicketHistorial | None:
        H = m.TicketHistorial
        return self.session.scalar(select(H).where(H.ticket_id == t.id, H.campo == "estado", H.valor_nuevo == Estado.PENDIENTE_CLIENTE)
                                   .order_by(H.fecha.desc(), H.id.desc()).limit(1))

    def _enviados(self, t: m.Ticket, desde: datetime) -> list[m.TicketHistorial]:
        H = m.TicketHistorial
        return list(self.session.scalars(select(H).where(H.ticket_id == t.id, H.accion == ACCION, H.fecha >= desde)
                                         .order_by(H.fecha, H.id)))

    @staticmethod
    def _sumar_dias(cal, inicio: datetime, dias: int) -> datetime:
        d, n = inicio, 0
        while n < dias:
            d += timedelta(days=1)
            if cal.tramos_del_dia(cal._a_local(d).date()):
                n += 1
        return d

    def estado(self, t: m.Ticket) -> dict | None:
        """Resumen para el detalle del ticket (solo en Pendiente Cliente)."""
        if t.estado != Estado.PENDIENTE_CLIENTE:
            return None
        from app.application.services.ticket_service import TicketService

        inicio = self._inicio(t)
        if inicio is None:
            return None
        total, dias = self._parametros()
        filas = self._enviados(t, inicio.fecha)
        recordatorios = [f for f in filas if f.campo != SIN_RESPUESTA]
        cal = TicketService(self.session).sla.cal
        base = recordatorios[-1].fecha if recordatorios else inicio.fecha
        proximo = self._sumar_dias(cal, base, dias) if len(recordatorios) < total else None
        limite = self._sumar_dias(cal, recordatorios[-1].fecha, dias) if total and len(recordatorios) >= total else None
        return {
            "desde": _iso(inicio.fecha), "motivo": inicio.detalle, "total": total, "dias": dias,
            "enviados": [{"n": i + 1, "fecha": _iso(f.fecha), "manual": f.usuario_id is not None} for i, f in enumerate(recordatorios)],
            "proximo": _iso(proximo),
            "limite_cierre": _iso(limite),
            "sin_respuesta": any(f.campo == SIN_RESPUESTA for f in filas),
        }

    # ------------------------------------------------------------ envío
    def _enviar(self, t: m.Ticket, n: int, total: int, inicio: m.TicketHistorial, u: m.Usuario | None, ahora: datetime, dias: int) -> None:
        from app.application.services.ticket_service import TicketService
        from app.application.services.notificacion_service import fecha_local

        svc = TicketService(self.session)
        final = n >= total
        limite = self._sumar_dias(svc.sla.cal, ahora, dias)
        motivo = (inicio.detalle or "").removeprefix("Automático: ")[:900] or "Información para continuar con su solicitud."
        titulo = f"{t.numero}: último recordatorio" if final else f"{t.numero}: recordatorio {n} de {total}"
        texto = (f"Si no responde hasta el {fecha_local(limite)}, el responsable procederá con el cierre del ticket." if final
                 else f"El equipo espera su respuesta para continuar con «{t.asunto}».")
        svc.notif.notificar([t.solicitante], "RECORDATORIO", titulo, texto, t, "AVISO")
        svc.correo_solicitante("RECORDATORIO_FINAL" if final else "RECORDATORIO_PENDIENTE", t, cc=svc._cc_validos(t, svc.copias(t)),
                               n=str(n), total=str(total), motivo=motivo, desde=fecha_local(inicio.fecha), limite=fecha_local(limite))
        quien = f" (enviado por {u.nombre})" if u else ""
        svc._hist(t, u, ACCION, "recordatorio", None, f"{n} de {total}",
                  (f"Último recordatorio al solicitante: se le avisó que el ticket se cerrará sin respuesta{quien}" if final
                   else f"Recordatorio {n} de {total} al solicitante{quien}"), ahora)

    def enviar_ahora(self, ticket_id: int, ctx: Contexto) -> m.Ticket:
        """Botón «Enviar recordatorio ahora» del responsable."""
        from app.application.services.ticket_service import TicketService

        svc = TicketService(self.session)
        t = svc.obtener(ticket_id, ctx.usuario)
        if not svc.es_gestor(ctx.usuario, t):
            raise ReglaNegocio("Solo el responsable del ticket o la supervisión pueden enviar recordatorios")
        if t.estado != Estado.PENDIENTE_CLIENTE:
            raise ReglaNegocio("El ticket no está en Pendiente Cliente")
        inicio = self._inicio(t)
        total, dias = self._parametros()
        enviados = [f for f in self._enviados(t, inicio.fecha) if f.campo != SIN_RESPUESTA] if inicio else []
        if not inicio or len(enviados) >= total:
            raise ReglaNegocio("Ya se enviaron todos los recordatorios")
        self._enviar(t, len(enviados) + 1, total, inicio, ctx.usuario, utcnow(), dias)
        return t

    def procesar(self) -> dict:
        """Ciclo del worker."""
        from app.application.services.ticket_service import TicketService

        self.asegurar()
        total, dias = self._parametros()
        if total <= 0:
            return {"recordatorios": 0}
        svc = TicketService(self.session)
        ahora = utcnow()
        enviados = avisados = 0
        for t in self.session.scalars(select(m.Ticket).where(m.Ticket.estado == Estado.PENDIENTE_CLIENTE, m.Ticket.eliminado == False)).unique():
            inicio = self._inicio(t)
            if inicio is None:
                continue
            filas = self._enviados(t, inicio.fecha)
            hechos = [f for f in filas if f.campo != SIN_RESPUESTA]
            base = hechos[-1].fecha if hechos else inicio.fecha
            if self._sumar_dias(svc.sla.cal, base, dias) > ahora:
                continue
            if len(hechos) < total:
                self._enviar(t, len(hechos) + 1, total, inicio, None, ahora, dias)
                enviados += 1
            elif not any(f.campo == SIN_RESPUESTA for f in filas):
                # Venció el plazo del último recordatorio: el responsable decide y cierra (el sistema no cierra solo)
                svc.notif.notificar([t.responsable, svc._supervisor(t) if t.responsable is None else None], "SIN_RESPUESTA",
                                    f"{t.numero}: sin respuesta tras {total} recordatorios",
                                    "El solicitante no respondió. Puede proceder con el cierre del ticket.", t, "AVISO")
                svc._hist(t, None, ACCION, SIN_RESPUESTA, None, None,
                          f"Sin respuesta tras {total} recordatorios: se avisó al responsable para proceder con el cierre", ahora)
                avisados += 1
        self.session.commit()
        return {"recordatorios": enviados, "sin_respuesta": avisados}
