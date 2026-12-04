"""Notificaciones dentro del sistema y correos encolados con plantillas."""
from __future__ import annotations

import html
import logging
from collections.abc import Iterable

from sqlalchemy.orm import Session

from app.application.formato import a_html, sin_formato
from app.core.config import settings
from app.core.security import utcnow
from app.infrastructure.db import models as m
from app.infrastructure.email.smtp import plantilla_base
from app.infrastructure.repositories.repositorios import CatalogoRepository

log = logging.getLogger(__name__)

TZ_LABEL = "hora Ecuador"
# Plantillas que no llevan el botón de seguimiento (ya tienen su propio enlace o no son del solicitante)
SIN_SEGUIMIENTO = {"SEGUIMIENTO_ENLACE", "RESPUESTA_COPIA", "TICKETS_UNIDOS", "PROVEEDOR_CASO"}
BOTON_SEGUIMIENTO = (
    '<div style="text-align:center;margin:22px 0 8px"><a href="{url_seguimiento}" style="background:#1367AC;color:#fff;'
    'padding:11px 22px;border-radius:6px;text-decoration:none;font-weight:600">Ver el estado de mi solicitud</a>'
    '<div style="color:#5A6577;font-size:12px;margin-top:8px">No necesita usuario ni contraseña. Este enlace es solo para usted: '
    'no lo reenvíe.</div></div>'
)


def fecha_local(d) -> str:
    if d is None:
        return "—"
    from datetime import timezone
    from zoneinfo import ZoneInfo

    return d.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(settings.ZONA_HORARIA)).strftime("%d/%m/%Y %H:%M")


# Variables de las plantillas que llevan texto escrito por personas: no van en correos de tickets confidenciales (42)
CONTENIDO_CONFIDENCIAL = {"asunto", "comentario", "solucion", "detalle", "descripcion", "motivo", "novedad",
                          "titulo_problema", "problema"}


def cuentas_sistema() -> set[str]:
    """Direcciones de cuentas técnicas que figuran como solicitante pero no deben recibir correos."""
    return {settings.BUZON_CORREO.lower(), settings.FORMULARIO_WEB_CORREO.lower()}


class NotificacionService:
    def __init__(self, session: Session):
        self.session = session
        self.catalogo = CatalogoRepository(session)

    def notificar(
        self, usuarios: Iterable[m.Usuario | None], tipo: str, titulo: str, mensaje: str,
        ticket: m.Ticket | None = None, severidad: str = "INFO",
    ) -> None:
        vistos: set[int] = set()
        for u in usuarios:
            if u is None or u.id in vistos or not u.activo:
                continue
            vistos.add(u.id)
            self.session.add(
                m.Notificacion(usuario_id=u.id, ticket_id=ticket.id if ticket else None, tipo=tipo, severidad=severidad,
                               titulo=titulo[:200], mensaje=mensaje[:1000], fecha=utcnow())
            )

    def contexto_ticket(self, t: m.Ticket, **extra) -> dict[str, str]:
        ctx = {
            "numero": t.numero,
            "asunto": t.asunto,
            "categoria": t.categoria.nombre if t.categoria else "",
            "subcategoria": t.subcategoria.nombre if t.subcategoria else "",
            "prioridad": t.prioridad.nombre if t.prioridad else "",
            "responsable": t.responsable.nombre if t.responsable else "Sin asignar",
            "solicitante": t.solicitante_nombre,
            "sla_pct": f"{float(t.sla_consumido_pct or 0):.0f}",
            "sla_respuesta_vence": f"{fecha_local(t.sla_respuesta_vence)} ({TZ_LABEL})",
            "sla_resolucion_vence": f"{fecha_local(t.sla_resolucion_vence)} ({TZ_LABEL})",
            "estado": t.estado_rel.nombre if t.estado_rel else t.estado,
            "url": f"{settings.APP_URL}/tickets/{t.id}",
        }
        ctx.update({k: str(v) for k, v in extra.items()})
        return ctx

    def correo(self, codigo: str, destinatarios: Iterable[m.Usuario | None], ticket: m.Ticket, *,
               cc: Iterable[str] | None = None, **extra) -> bool:
        """Un correo por destinatario. `cc` (personas en copia) se agrega solo al primero que se envía."""
        plantilla = self.catalogo.plantilla(codigo)
        if plantilla is None:
            log.warning("Plantilla de correo %s no encontrada", codigo)
            return False
        enviados: set[str] = cuentas_sistema()   # nunca se escribe al buzón de soporte ni a la cuenta del formulario
        copia = list(cc or [])
        alguno = False
        enlace = None
        if "url_seguimiento" not in extra and codigo not in SIN_SEGUIMIENTO:
            from app.application.services.seguimiento_service import SeguimientoService

            enlace = SeguimientoService(self.session).url(ticket)
        for u in destinatarios:
            if u is None or not u.activo or u.correo.lower() in enviados:
                continue
            enviados.add(u.correo.lower())
            cc_u = [c for c in copia if c != u.correo.lower()]
            datos = extra
            if enlace and u.id == ticket.solicitante_id and not cc_u:   # el botón es personal: no va en correos con personas en copia
                datos = {**extra, "url_seguimiento": enlace}
            self._encolar(plantilla, codigo, u.correo, u.nombre, ticket, datos, cc_u)
            copia, alguno = [], True
        return alguno

    def correo_directo(self, codigo: str, para: str, nombre: str, ticket: m.Ticket, *,
                       cc: Iterable[str] | None = None, **extra) -> bool:
        """Correo a una dirección que puede no ser usuario de la Mesa (remitente externo del buzón)."""
        plantilla = self.catalogo.plantilla(codigo)
        if plantilla is None or not para or para.lower() in cuentas_sistema():
            return False
        if "url_seguimiento" not in extra and codigo not in SIN_SEGUIMIENTO:
            from app.application.services.seguimiento_service import SeguimientoService

            enlace = SeguimientoService(self.session).url(ticket)
            if enlace:   # remitente externo: el correo lleva el botón «Ver el estado de mi solicitud»
                extra["url_seguimiento"] = enlace
        self._encolar(plantilla, codigo, para, nombre, ticket, extra, [c for c in (cc or []) if c != para.lower()])
        return True

    def correo_copias(self, codigo: str, correos: Iterable[str], ticket: m.Ticket, **extra) -> bool:
        """Un solo correo dirigido a las personas en copia (cuando el solicitante no recibe correo)."""
        para = [c for c in correos if c.lower() not in cuentas_sistema()]
        plantilla = self.catalogo.plantilla(codigo)
        if plantilla is None or not para:
            return False
        self._encolar(plantilla, codigo, ", ".join(para), "", ticket, extra, [])
        return True

    def _encolar(self, plantilla: m.PlantillaCorreo, codigo: str, para: str, nombre: str, ticket: m.Ticket, extra: dict,
                 cc: list[str] | None = None) -> None:
        ctx = self.contexto_ticket(ticket, destinatario=nombre, **extra)
        if getattr(ticket, "clasificacion", None) == "CONFIDENCIAL":   # (42) solo el número y el enlace, nunca el contenido
            for k in CONTENIDO_CONFIDENCIAL & ctx.keys():
                ctx[k] = "Ticket confidencial" if k == "asunto" else "(Contenido confidencial: ábralo en la Mesa de Servicios)"
        asunto, cuerpo = plantilla.asunto, plantilla.cuerpo_html
        for k, v in ctx.items():
            seguro = v if k.startswith("url") else a_html(v) if k == "comentario" else html.escape(v)
            asunto = asunto.replace("{" + k + "}", sin_formato(v) if k == "comentario" else v)
            cuerpo = cuerpo.replace("{" + k + "}", seguro)
        if ctx.get("url_seguimiento") and "{url_seguimiento}" not in plantilla.cuerpo_html:
            cuerpo += BOTON_SEGUIMIENTO.replace("{url_seguimiento}", ctx["url_seguimiento"])
        copia = [c for c in (cc or []) if c.lower() not in cuentas_sistema()]
        self.session.add(
            m.ColaCorreo(para=para, cc=", ".join(copia)[:500] or None, asunto=asunto[:250], cuerpo_html=plantilla_base(cuerpo),
                         ticket_id=ticket.id, plantilla=codigo, estado="PENDIENTE", proximo_intento=utcnow(), fecha_creacion=utcnow())
        )

    def teams(self, evento: str, ticket: m.Ticket, detalle: str | None = None) -> None:
        """Encola la tarjeta de Teams; el worker la publica en el canal general y en el de la categoría."""
        if settings.TEAMS_ENABLED and evento in settings.TEAMS_EVENTOS:
            self.session.add(m.ColaTeams(ticket_id=ticket.id, evento=evento, detalle=(detalle or "")[:500] or None,
                                         estado="PENDIENTE", proximo_intento=utcnow(), fecha_creacion=utcnow()))
