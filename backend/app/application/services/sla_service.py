"""Aplicación del motor de SLA a los tickets: pausas, hitos, recálculo y escalamiento automático."""
from __future__ import annotations

import logging
import time as _time
from datetime import datetime
from decimal import Decimal

from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.domain.enums import Estado
from app.domain.sla import (CalendarioLaboral, DatosSla, avisos_configurados, calcular_sla, nuevos_umbrales, texto_minutos,
                            umbrales_configurados, umbrales_por_tiempo)
from app.infrastructure.db import models as m
from app.infrastructure.repositories.repositorios import CatalogoRepository, TicketRepository, UsuarioRepository, coordinadores

log = logging.getLogger(__name__)

# Estados en los que corre el reloj y tiene sentido avisar «vence en …»
ESTADOS_ACTIVOS_SLA = {Estado.NUEVO, Estado.ASIGNADO, Estado.EN_PROCESO, Estado.ESCALADO}

_CACHE: dict[tuple[str, int | None], tuple[float, CalendarioLaboral]] = {}
_TTL_SEG = 60


def invalidar_calendario() -> None:
    _CACHE.clear()


def cargar_calendario(session: Session, horario_id: int | None = None) -> CalendarioLaboral:
    """Calendario de una jornada (horario_id) o el predeterminado.

    Cada sucursal o turno tiene su jornada (p. ej. Guayaquil 08:00-17:00 con almuerzo 13:00-14:00). Los feriados
    sin sucursal aplican a todas; los de una sucursal solo a sus jornadas (24).
    """
    clave = (str(session.bind.url), horario_id)
    hit = _CACHE.get(clave)
    if hit and _time.monotonic() - hit[0] < _TTL_SEG:
        return hit[1]
    repo = CatalogoRepository(session)
    horario = session.get(m.HorarioLaboral, horario_id) if horario_id else None
    if horario is None or not horario.tramos:
        horario = repo.horario_predeterminado()
    if horario is None or not horario.tramos:
        cal = CalendarioLaboral.por_defecto()
    else:
        cal = CalendarioLaboral(zona_horaria=horario.zona_horaria)
        for tr in horario.tramos:
            cal.tramos_semana.setdefault(tr.dia_semana - 1, []).append((tr.hora_inicio, tr.hora_fin))
    sucursal = (horario.sucursal or "").strip().lower() if horario else ""
    for exc in repo.excepciones_calendario():
        if horario and exc.horario_id not in (None, horario.id):
            continue
        if exc.sucursal and exc.sucursal.strip().lower() != sucursal:
            continue
        if exc.tipo == "FERIADO":
            cal.feriados.add(exc.fecha)
        elif exc.hora_inicio and exc.hora_fin:
            cal.horarios_especiales.setdefault(exc.fecha, []).append((exc.hora_inicio, exc.hora_fin))
    _CACHE[clave] = (_time.monotonic(), cal)
    return cal


def horario_de_usuario(u: m.Usuario | None) -> int | None:
    return u.horario_id if u is not None else None


class SlaService:
    def __init__(self, session: Session):
        self.session = session
        self.cal = cargar_calendario(session)   # jornada predeterminada
        self.tickets = TicketRepository(session)

    def cal_de(self, t: m.Ticket) -> CalendarioLaboral:
        """Jornada con la que corre el SLA del ticket: la de quien lo atiende (o del solicitante si aún no tiene responsable)."""
        return cargar_calendario(self.session, t.horario_id) if getattr(t, "horario_id", None) else self.cal

    def ajustar_horario(self, t: m.Ticket, persona: m.Usuario | None, ahora: datetime | None = None) -> None:
        """Al asignar, el reloj pasa a la jornada del nuevo responsable (su turno de almuerzo no cuenta)."""
        nuevo = horario_de_usuario(persona)
        if persona is None or nuevo == t.horario_id:
            return
        t.horario_id = nuevo
        if t.fecha_resolucion is not None:
            return
        self.recalcular(t, ahora or utcnow())

    # -------------------------------------------------------------- políticas
    def minutos_sla(self, categoria_id: int, prioridad: m.Prioridad) -> tuple[int, int]:
        pol = CatalogoRepository(self.session).politica(categoria_id, prioridad.id)
        if pol:
            return pol.sla_respuesta_min, pol.sla_resolucion_min
        return prioridad.sla_respuesta_min, prioridad.sla_resolucion_min

    @staticmethod
    def _datos(t: m.Ticket) -> DatosSla:
        return DatosSla(
            fecha_creacion=t.fecha_creacion,
            sla_respuesta_min=t.sla_respuesta_min,
            sla_resolucion_min=t.sla_resolucion_min,
            sla_minutos_pausa=t.sla_minutos_pausa or 0,
            sla_minutos_extension=t.sla_minutos_extension or 0,
            sla_pausa_desde=t.sla_pausa_desde,
            fecha_primera_respuesta=t.fecha_primera_respuesta,
            fecha_resolucion=t.fecha_resolucion,
        )

    def recalcular(self, t: m.Ticket, ahora: datetime | None = None) -> None:
        """Actualiza consumo, porcentaje y vencimientos del ticket."""
        ahora = ahora or utcnow()
        r = calcular_sla(self._datos(t), ahora, self.cal_de(t))
        t.sla_minutos_consumidos = r.minutos_consumidos
        t.sla_consumido_pct = Decimal(str(min(r.porcentaje, 99999)))
        t.sla_resolucion_vence = r.resolucion_vence
        if t.fecha_primera_respuesta is None:   # una vez respondido, el vencimiento de respuesta queda fijo
            t.sla_respuesta_vence = r.respuesta_vence

    def inicializar(self, t: m.Ticket, persona: m.Usuario | None = None) -> None:
        """persona: quien lo atenderá o, si aún no hay responsable, el solicitante; define la jornada del reloj."""
        if persona is not None and getattr(t, "horario_id", None) is None:
            t.horario_id = horario_de_usuario(persona)
        cal = self.cal_de(t)
        t.sla_respuesta_vence = cal.sumar_minutos(t.fecha_creacion, t.sla_respuesta_min)
        t.sla_resolucion_vence = cal.sumar_minutos(t.fecha_creacion, t.sla_resolucion_min)
        self.recalcular(t, t.fecha_creacion)

    # ------------------------------------------------------------------ pausa
    def pausar(self, t: m.Ticket, estado: str, usuario_id: int | None, ahora: datetime) -> None:
        if t.sla_pausa_desde is not None:
            pausa = self.tickets.pausa_abierta(t.id)
            if pausa:
                pausa.estado = estado
            return
        self.recalcular(t, ahora)
        t.sla_pausa_desde = ahora
        self.session.add(m.SlaPausa(ticket_id=t.id, estado=estado, inicio=ahora, usuario_id=usuario_id))

    def reanudar(self, t: m.Ticket, ahora: datetime) -> None:
        if t.sla_pausa_desde is None:
            return
        minutos = self.cal_de(t).minutos_laborables(t.sla_pausa_desde, ahora)
        t.sla_minutos_pausa = (t.sla_minutos_pausa or 0) + minutos
        pausa = self.tickets.pausa_abierta(t.id)
        if pausa:
            pausa.fin, pausa.minutos_laborables = ahora, minutos
        t.sla_pausa_desde = None
        self.recalcular(t, ahora)

    # ------------------------------------------------------------------ hitos
    def registrar_primera_respuesta(self, t: m.Ticket, ahora: datetime) -> None:
        if t.fecha_primera_respuesta is not None:
            return
        self.recalcular(t, ahora)
        t.fecha_primera_respuesta = ahora
        pausa_previa = t.sla_minutos_pausa or 0
        t.minutos_respuesta = max(self.cal_de(t).minutos_laborables(t.fecha_creacion, ahora) - pausa_previa, 0)
        t.sla_respuesta_cumplido = ahora <= t.sla_respuesta_vence
        if not t.sla_respuesta_cumplido and not self.tickets.existe_incumplimiento(t.id, "RESPUESTA"):
            self._registrar_incumplimiento(t, "RESPUESTA", t.sla_respuesta_vence, ahora)

    def registrar_resolucion(self, t: m.Ticket, ahora: datetime) -> None:
        self.recalcular(t, ahora)
        t.fecha_resolucion = ahora
        t.minutos_resolucion = t.sla_minutos_consumidos
        limite = t.sla_resolucion_min + (t.sla_minutos_extension or 0)
        t.sla_resolucion_cumplido = (not t.sla_incumplido) and t.sla_minutos_consumidos <= limite

    def reabrir(self, t: m.Ticket, ahora: datetime) -> None:
        """El tiempo en Resuelto/Cerrado no cuenta; el reloj continúa desde el consumo previo."""
        self.reanudar(t, ahora)
        t.fecha_resolucion = None
        t.fecha_cierre = None
        t.sla_resolucion_cumplido = None
        t.minutos_resolucion = None
        self.recalcular(t, ahora)

    def _registrar_incumplimiento(self, t: m.Ticket, tipo: str, vencimiento: datetime, ahora: datetime) -> None:
        self.session.add(
            m.SlaIncumplimiento(ticket_id=t.id, tipo=tipo, responsable_id=t.responsable_id, categoria_id=t.categoria_id,
                                prioridad_id=t.prioridad_id, fecha_vencimiento=vencimiento, fecha_registro=ahora)
        )

    # ------------------------------------------------------ tiempo restante
    def minutos_restantes(self, vence: datetime | None, ahora: datetime, t: m.Ticket | None = None) -> int:
        """Minutos laborables que faltan para `vence` (negativo si ya venció), en la jornada del ticket."""
        if vence is None:
            return 0
        cal = self.cal_de(t) if t is not None else self.cal
        if vence > ahora:
            return cal.minutos_laborables(ahora, vence)
        return -max(cal.minutos_laborables(vence, ahora), 1)

    def proximo_vencimiento(self, t: m.Ticket, ahora: datetime) -> tuple[str, datetime, int] | None:
        """(tipo, fecha, minutos que faltan) del próximo plazo del ticket abierto; None si está en pausa o terminado."""
        if t.estado not in ESTADOS_ACTIVOS_SLA or t.sla_pausa_desde is not None or t.sla_excluido:
            return None
        if t.fecha_primera_respuesta is None and t.sla_respuesta_vence and t.sla_respuesta_vence > ahora \
                and t.sla_respuesta_vence < t.sla_resolucion_vence:
            return "RESPUESTA", t.sla_respuesta_vence, self.minutos_restantes(t.sla_respuesta_vence, ahora, t)
        return "RESOLUCION", t.sla_resolucion_vence, self.minutos_restantes(t.sla_resolucion_vence, ahora, t)

    # ------------------------------------------------------- motor periódico
    def evaluar_tickets_abiertos(self, ahora: datetime | None = None) -> dict[str, int]:
        """Recalcula el SLA de los tickets abiertos y dispara los escalamientos (75/90/100 % por defecto). Lo invoca el worker."""
        from app.application.services.notificacion_service import NotificacionService

        ahora = ahora or utcnow()
        notif = NotificacionService(self.session)
        usuarios = UsuarioRepository(self.session)
        coord = coordinadores(self.session)
        config = CatalogoRepository(self.session).configuracion()
        umbrales = umbrales_configurados(config)
        avisos = avisos_configurados(config)
        stats = {"evaluados": 0, "aviso_75": 0, "aviso_90": 0, "vencidos": 0, "respuesta_vencida": 0, "aviso_respuesta": 0}

        for t in self.tickets.abiertos_para_sla():
            stats["evaluados"] += 1
            self.recalcular(t, ahora)

            # Incumplimiento de primera respuesta (se registra una vez)
            if (t.fecha_primera_respuesta is None and t.sla_pausa_desde is None and ahora > t.sla_respuesta_vence
                    and t.sla_respuesta_cumplido is None):
                t.sla_respuesta_cumplido = False
                if not self.tickets.existe_incumplimiento(t.id, "RESPUESTA"):
                    self._registrar_incumplimiento(t, "RESPUESTA", t.sla_respuesta_vence, ahora)
                stats["respuesta_vencida"] += 1

            if t.sla_pausa_desde is not None:
                continue
            supervisor = t.categoria.supervisor or (usuarios.get(t.responsable.supervisor_id) if t.responsable and t.responsable.supervisor_id else None)

            # Aviso previo de primera respuesta (una vez por ticket)
            if (avisos.respuesta_min and t.fecha_primera_respuesta is None and not t.sla_aviso_respuesta
                    and t.sla_respuesta_vence and t.sla_respuesta_vence > ahora):
                falta = self.minutos_restantes(t.sla_respuesta_vence, ahora, t)
                if falta <= avisos.respuesta_min:
                    t.sla_aviso_respuesta = True
                    stats["aviso_respuesta"] += 1
                    destino = t.responsable or supervisor
                    notif.notificar([destino], "SLA_AVISO_RESPUESTA", f"{t.numero}: falta la 1.ª respuesta",
                                    f"Le quedan {texto_minutos(falta)} para responder al solicitante · «{t.asunto}».", t, "AVISO")
                    notif.correo("SLA_AVISO_RESPUESTA", [destino], t, restante=texto_minutos(falta))

            pct = float(t.sla_consumido_pct)
            if avisos.por_tiempo:
                restante = self.minutos_restantes(t.sla_resolucion_vence, ahora, t)
                alcanzados = umbrales_por_tiempo(pct, restante, t.sla_nivel_alerta or 0, umbrales, avisos)
            else:
                restante = None
                alcanzados = nuevos_umbrales(pct, t.sla_nivel_alerta or 0, umbrales)
            for umbral in alcanzados:
                t.sla_nivel_alerta = umbral
                falta = texto_minutos(restante) if restante is not None and restante > 0 else None
                if umbral == umbrales[0]:
                    stats["aviso_75"] += 1
                    destino = t.responsable or supervisor
                    if falta:
                        notif.notificar([destino], "SLA_75", f"{t.numero} vence en {falta}",
                                        f"{t.prioridad.nombre} · «{t.asunto}».", t, "AVISO")
                        notif.correo("SLA_AVISO_1", [destino], t, restante=falta)
                    else:
                        notif.notificar([destino], "SLA_75", f"{t.numero}: SLA al {umbral} %",
                                        f"«{t.asunto}» consumió el {pct:.0f} % de su SLA.", t, "AVISO")
                        notif.correo("SLA_75", [destino], t)
                    notif.teams("SLA_75", t)
                    escalado_a = destino
                elif umbral == umbrales[1]:
                    stats["aviso_90"] += 1
                    quien = t.responsable.nombre if t.responsable else "sin responsable"
                    if falta:
                        notif.notificar([t.responsable], "SLA_90", f"{t.numero} vence en {falta}",
                                        f"{t.prioridad.nombre} · haga la gestión o pida más tiempo al supervisor · «{t.asunto}».", t, "CRITICO")
                        notif.notificar([supervisor, *coord], "SLA_90", f"{t.numero} vence en {falta}",
                                        f"«{t.asunto}» ({quien}) está por vencer.", t, "AVISO")
                        notif.correo("SLA_AVISO_2", [t.responsable, supervisor], t, restante=falta)
                    else:
                        notif.notificar([supervisor, *coord], "SLA_90", f"{t.numero}: SLA al {umbral} %",
                                        f"«{t.asunto}» ({quien}) está por vencer.", t, "AVISO")
                        notif.correo("SLA_90", [supervisor], t)
                    notif.teams("SLA_90", t)
                    escalado_a = supervisor
                else:
                    stats["vencidos"] += 1
                    t.sla_incumplido = True
                    if not self.tickets.existe_incumplimiento(t.id, "RESOLUCION"):
                        self._registrar_incumplimiento(t, "RESOLUCION", t.sla_resolucion_vence, ahora)
                    anterior = t.estado
                    if t.estado != Estado.ESCALADO:
                        t.estado = Estado.ESCALADO
                        self.session.add(m.TicketHistorial(ticket_id=t.id, accion="CAMBIO_ESTADO", campo="estado", valor_anterior=anterior,
                                                           valor_nuevo=Estado.ESCALADO, detalle="Escalamiento automático por SLA vencido", fecha=ahora))
                    notif.notificar([t.responsable, supervisor, *coord], "SLA_VENCIDO", f"{t.numero}: SLA incumplido",
                                    f"«{t.asunto}» venció su SLA y fue escalado automáticamente.", t, "CRITICO")
                    notif.correo("SLA_VENCIDO", [supervisor, *coord], t)
                    notif.teams("SLA_VENCIDO", t)
                    escalado_a = supervisor
                motivo = f"SLA consumido al {umbral} %" if umbral == umbrales[2] or not falta else f"Faltan {falta} para vencer"
                self.session.add(
                    m.TicketEscalamiento(ticket_id=t.id, nivel=umbral, tipo="AUTOMATICO", escalado_a=escalado_a.id if escalado_a else None,
                                         motivo=motivo, sla_consumido_pct=t.sla_consumido_pct, fecha=ahora)
                )
        self.session.flush()
        return stats
