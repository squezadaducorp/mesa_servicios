"""Proceso en segundo plano: motor de SLA, escalamiento, cierre automático y envío de correos.

Uso:  python -m app.worker          (bucle continuo)
      python -m app.worker --una-vez
"""
from __future__ import annotations

import argparse
import logging
import os
import signal
import socket
import time
from datetime import timedelta

from sqlalchemy import select

from app.application.services.ia_service import IaService
from app.application.services.sla_service import SlaService
from app.application.services.ticket_service import TicketService
from app.application.errores import Contexto
from app.core.config import settings
from app.core.security import utcnow
from app.domain.enums import Estado
from app.infrastructure.db import models as m
from app.infrastructure.db.session import SessionLocal
from app.infrastructure.email.smtp import enviador as crear_enviador
from app.infrastructure.repositories.repositorios import CatalogoRepository, UsuarioRepository

logging.basicConfig(level=settings.LOG_LEVEL, format="%(asctime)s %(levelname)s [worker] %(message)s")
log = logging.getLogger("aducorp.worker")

PROPIETARIO = f"{socket.gethostname()}:{os.getpid()}"
_detener = False


def _senal(*_):
    global _detener
    _detener = True
    log.info("Señal de parada recibida; terminando el ciclo actual")


def tomar_bloqueo(session, nombre: str, segundos: int) -> bool:
    """Lease en BD para que solo un worker procese a la vez (si se levantan varios)."""
    ahora = utcnow()
    b = session.get(m.BloqueoProceso, nombre, with_for_update=True)
    if b is None:
        session.add(m.BloqueoProceso(nombre=nombre, propietario=PROPIETARIO, expira=ahora + timedelta(seconds=segundos)))
    elif b.propietario != PROPIETARIO and b.expira > ahora:
        return False
    else:
        b.propietario, b.expira = PROPIETARIO, ahora + timedelta(seconds=segundos)
    session.commit()
    return True


def liberar_bloqueos() -> None:
    with SessionLocal() as session:
        for b in session.scalars(select(m.BloqueoProceso).where(m.BloqueoProceso.propietario == PROPIETARIO)):
            b.expira = utcnow()
        session.commit()


def ciclo_sla() -> dict:
    with SessionLocal() as session:
        if not tomar_bloqueo(session, "motor_sla", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        stats = SlaService(session).evaluar_tickets_abiertos()
        from app.application.services.proveedor_service import ProveedorService

        stats["proveedores"] = ProveedorService(session).procesar()   # plazo del proveedor y contratos por vencer (33)
        # Riesgo de incumplimiento (IA local) para tickets abiertos
        ia = IaService(session)
        abiertos = session.scalars(select(m.Ticket).where(m.Ticket.eliminado == False,
                                                          m.Ticket.estado.in_(["NUEVO", "ASIGNADO", "EN_PROCESO", "ESCALADO"]))).unique().all()
        carga = UsuarioRepository(session).carga_abierta(list({t.responsable_id for t in abiertos if t.responsable_id}))
        for t in abiertos:
            ia.riesgo(t, carga.get(t.responsable_id, 0))
        session.commit()
        return stats


def ciclo_cierre_automatico() -> int:
    """Cierra los tickets resueltos tras N horas laborables sin reapertura (configuración ticket.cierre_automatico_h)."""
    with SessionLocal() as session:
        horas = int(CatalogoRepository(session).configuracion().get("ticket.cierre_automatico_h", "72"))
        if horas <= 0:
            return 0
        svc = TicketService(session)
        ahora = utcnow()
        cerrados = 0
        for t in session.scalars(select(m.Ticket).where(m.Ticket.estado == Estado.RESUELTO, m.Ticket.eliminado == False)).unique():
            if t.fecha_resolucion and svc.sla.cal.minutos_laborables(t.fecha_resolucion, ahora) >= horas * 60:
                svc._aplicar_estado(t, Estado.RESUELTO, Estado.CERRADO, None, Contexto(ip="worker", equipo=PROPIETARIO), ahora,
                                    motivo=f"Automático: cierre tras {horas} h laborables en Resuelto sin respuesta del solicitante")
                cerrados += 1
        session.commit()
        return cerrados


def ciclo_recordatorios() -> dict:
    """Recordatorios al solicitante de los tickets en Pendiente Cliente (no cierra tickets)."""
    from app.application.services.recordatorio_service import RecordatorioService

    with SessionLocal() as session:
        return RecordatorioService(session).procesar()


def ciclo_ausencias() -> dict:
    """Inicia y termina las ausencias programadas (reasigna y devuelve tickets)."""
    from app.application.services.ausencia_service import AusenciaService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "ausencias", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = AusenciaService(session).procesar()
        session.commit()
        return r


def ciclo_resumen_diario() -> dict:
    """Correo de la mañana a cada responsable con los tickets que le vencen hoy (sla.resumen_diario_hora)."""
    from app.application.services.resumen_service import ResumenDiarioService

    with SessionLocal() as session:
        svc = ResumenDiarioService(session)
        if not svc.corresponde(utcnow()):
            return {"omitido": "no corresponde"}
        if not tomar_bloqueo(session, "resumen_diario", 600):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = svc.enviar()
        session.commit()
        return r


def ciclo_correos(lote: int = 50) -> dict:
    enviador = crear_enviador()
    enviados = errores = 0
    with SessionLocal() as session:
        pendientes = session.scalars(
            select(m.ColaCorreo).where(m.ColaCorreo.estado.in_(["PENDIENTE", "ERROR"]), m.ColaCorreo.proximo_intento <= utcnow(),
                                       m.ColaCorreo.intentos < 6).order_by(m.ColaCorreo.id).limit(lote)
        ).all()
        for c in pendientes:
            try:
                if c.adjunto_nombre and c.adjunto:
                    enviador.enviar(c.para, c.asunto, c.cuerpo_html, c.cc, adjunto=(c.adjunto_nombre, c.adjunto))
                else:
                    enviador.enviar(c.para, c.asunto, c.cuerpo_html, c.cc)
                c.estado, c.fecha_envio = "ENVIADO", utcnow()
                enviados += 1
            except Exception as exc:   # reintento con backoff exponencial: 1, 2, 4, 8, 16 min
                c.intentos += 1
                c.estado, c.ultimo_error = "ERROR", str(exc)[:1000]
                c.proximo_intento = utcnow() + timedelta(minutes=2 ** (c.intentos - 1))
                if c.intentos >= 6:
                    c.estado = "DESCARTADO"
                errores += 1
                log.warning("Error enviando correo %s a %s: %s", c.id, c.para, exc)
            session.commit()
    return {"enviados": enviados, "errores": errores}


def ciclo_recurrentes() -> dict:
    """Crea los tickets programados (mantenimientos preventivos, tareas mensuales…)."""
    from app.application.services.recurrentes_service import RecurrentesService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "recurrentes", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = RecurrentesService(session).procesar()
        session.commit()
        return r


def ciclo_reportes() -> dict:
    """Envía por correo los reportes programados (p. ej. el semanal a gerencia)."""
    from app.application.services.reportes_programados_service import ReportesProgramadosService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "reportes_programados", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = ReportesProgramadosService(session).procesar()
        from app.application.services.panel_service import PanelService

        r["panel"] = PanelService(session).procesar()   # PDF del panel gerencial, primer día hábil del mes (32)
        session.commit()
        return r


def ciclo_aprobaciones() -> dict:
    """Recuerda y escala las aprobaciones pendientes (mejora 21)."""
    from app.application.services.aprobacion_service import AprobacionService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "aprobaciones", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = AprobacionService(session).procesar(utcnow())
        from app.application.services.cambio_service import CambioService

        r["cambios"] = CambioService(session).procesar(utcnow())   # recordatorio a Jefe de TI / Gerencia (27)
        session.commit()
        return r


def ciclo_buzon() -> dict:
    """Lee el buzón compartido de Exchange Online: crea tickets y agrega respuestas."""
    if not settings.BUZON_ENABLED:
        return {"omitido": "BUZON_ENABLED=false"}
    from app.application.services.buzon_service import BuzonService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "buzon", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        return BuzonService(session).procesar()


def ciclo_teams() -> dict:
    if not settings.TEAMS_ENABLED:
        return {"omitido": "TEAMS_ENABLED=false"}
    from app.application.services.teams_service import TeamsService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "teams", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        return TeamsService(session).procesar_cola()


_ultima_sync_entra = 0.0


def ciclo_entra() -> dict:
    """Sincroniza usuarios y roles desde los grupos de Entra ID cada ENTRA_SYNC_MINUTOS."""
    global _ultima_sync_entra
    if not settings.entra_activo or settings.ENTRA_SYNC_MINUTOS <= 0:
        return {"omitido": "sin sincronización programada"}
    if time.monotonic() - _ultima_sync_entra < settings.ENTRA_SYNC_MINUTOS * 60 and _ultima_sync_entra:
        return {"omitido": "aún no corresponde"}
    from app.application.services.entra_service import EntraService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "sync_entra", settings.ENTRA_SYNC_MINUTOS * 60):
            return {"omitido": "otro worker tiene el bloqueo"}
        _ultima_sync_entra = time.monotonic()
        return EntraService(session).sincronizar_grupos()


def ciclo_cumplimiento() -> dict:
    """ISO 27001: revisión trimestral de accesos, bajas por inactividad (38) y aviso mensual de depuración (42)."""
    from app.application.services.retencion_service import RetencionService
    from app.application.services.revision_acceso_service import RevisionAccesoService

    with SessionLocal() as session:
        if not tomar_bloqueo(session, "cumplimiento", settings.WORKER_INTERVALO_SEG * 3):
            return {"omitido": "otro worker tiene el bloqueo"}
        r = RevisionAccesoService(session).procesar(utcnow())
        r["retencion"] = RetencionService(session).procesar(utcnow())
        session.commit()
        return r


def ejecutar_ciclo() -> None:
    for nombre, fn in (("ausencias", ciclo_ausencias), ("sla", ciclo_sla), ("resumen", ciclo_resumen_diario),
                       ("cierre", ciclo_cierre_automatico), ("recordatorios", ciclo_recordatorios), ("recurrentes", ciclo_recurrentes), ("reportes", ciclo_reportes),
                       ("aprobaciones", ciclo_aprobaciones), ("cumplimiento", ciclo_cumplimiento),
                       ("buzon", ciclo_buzon), ("correo", ciclo_correos),
                       ("teams", ciclo_teams), ("entra", ciclo_entra)):
        try:
            r = fn()
            log.info("Ciclo %s: %s", nombre, r)
        except Exception:
            log.exception("Fallo en el ciclo %s", nombre)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--una-vez", action="store_true")
    args = ap.parse_args()
    signal.signal(signal.SIGTERM, _senal)
    signal.signal(signal.SIGINT, _senal)
    log.info("Worker iniciado (%s), intervalo %ss, correo %s (%s), buzón %s, Teams %s, Entra ID %s", PROPIETARIO, settings.WORKER_INTERVALO_SEG,
             "habilitado" if settings.EMAIL_ENABLED else "simulado", settings.EMAIL_TRANSPORTE,
             settings.BUZON_CORREO if settings.BUZON_ENABLED else "apagado", "activo" if settings.TEAMS_ENABLED else "apagado",
             "activo" if settings.entra_activo else "apagado")
    while not _detener:
        inicio = time.monotonic()
        ejecutar_ciclo()
        if args.una_vez:
            break
        while not _detener and time.monotonic() - inicio < settings.WORKER_INTERVALO_SEG:
            time.sleep(1)
    liberar_bloqueos()


if __name__ == "__main__":
    main()
