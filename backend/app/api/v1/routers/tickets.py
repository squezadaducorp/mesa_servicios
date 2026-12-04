import json
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import FileResponse, Response
from sqlalchemy.orm import Session

from app.api.deps import DbSession, contexto, requiere
from app.application.errores import Contexto, ReglaNegocio
from app.application.schemas import esquemas as s
from app.application.services import export_service as ex
from app.domain.archivos import mime_descarga
from app.application.services.auditoria_service import AuditoriaService
from app.application.services.ia_service import IaService
from app.application.schemas.mejoras2 import PersonaEnNombre
from app.application.services.respuestas_service import RespuestasService
from app.application.services.ticket_service import MAX_ARCHIVOS_COMENTARIO, TicketService, a_detalle, a_listado
from app.core.config import settings
from app.core.security import utcnow
from app.domain.enums import AccionAuditoria, Permiso

router = APIRouter(prefix="/tickets", tags=["Tickets"])


def filtro_tickets(
    texto: str | None = None,
    estado: Annotated[list[str] | None, Query()] = None,
    categoria_id: int | None = None,
    subcategoria_id: int | None = None,
    prioridad_id: int | None = None,
    responsable_id: int | None = None,
    cliente_id: int | None = None,
    sla: Literal["CUMPLIDO", "INCUMPLIDO", "EN_CURSO", "EN_RIESGO"] | None = None,
    desde: date | None = None,
    hasta: date | None = None,
    solo_mios: bool = False,
    participe: bool = False,
    siguiendo: bool = False,
    vence: Literal["HOY", "VENCIDOS"] | None = None,
    orden: Literal["fecha_desc", "fecha_asc", "sla_desc", "prioridad", "vence"] = "fecha_desc",
) -> s.FiltroTickets:
    return s.FiltroTickets(**locals())


def _detalle(svc: TicketService, ticket_id: int, ctx: Contexto) -> dict:
    svc.session.flush()
    t = svc.obtener(ticket_id, ctx.usuario)
    svc.session.refresh(t)
    return a_detalle(svc, t, ctx.usuario)


@router.get("", response_model=s.Pagina[s.TicketListado], summary="Listar tickets visibles para el usuario")
def listar(
    f: s.FiltroTickets = Depends(filtro_tickets),
    pagina: int = Query(1, ge=1),
    tamano: int = Query(20, ge=1, le=200),
    ctx: Contexto = Depends(contexto),
    session: Session = DbSession,
):
    svc = TicketService(session)
    items, total = svc.listar(ctx.usuario, f, pagina, tamano)
    ahora = utcnow()
    return {"items": [a_listado(t, svc.sla, ahora) for t in items], "total": total, "pagina": pagina, "tamano": tamano}


@router.get("/alertas-sla", response_model=list[s.AlertaSla],
            summary="Mis tickets que vencen pronto (aviso en pantalla, según sla.aviso_previo_2_min)")
def alertas_sla(ctx: Contexto = Depends(contexto), session: Session = DbSession):
    return TicketService(session).alertas_sla(ctx.usuario)


@router.get("/exportar", summary="Exportar tickets filtrados a Excel, PDF o CSV")
def exportar(
    formato: Literal["xlsx", "pdf", "csv"] = "xlsx",
    f: s.FiltroTickets = Depends(filtro_tickets),
    ctx: Contexto = Depends(requiere(Permiso.DATOS_EXPORTAR)),
    session: Session = DbSession,
):
    svc = TicketService(session)
    tickets = list(session.scalars(svc.consulta(ctx.usuario, f).limit(50000)).unique())
    filas = [ex.fila_ticket(t) for t in tickets]
    subtitulo = f"{len(filas)} tickets · filtros: " + ", ".join(f"{k}={v}" for k, v in f.model_dump(exclude_none=True, exclude={"orden", "solo_mios", "participe", "siguiendo"}).items() if v) or "ninguno"
    AuditoriaService(session).registrar(ctx, AccionAuditoria.EXPORTACION, "tickets", None, {"formato": formato, "filas": len(filas), **f.model_dump(mode="json", exclude_none=True)})
    nombre = f"tickets_aducorp_{date.today():%Y%m%d}.{formato}"
    if formato == "xlsx":
        contenido, tipo = ex.excel([("Tickets", ex.COLUMNAS_TICKETS, filas)], subtitulo), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    elif formato == "csv":
        contenido, tipo = ex.csv_bytes(ex.COLUMNAS_TICKETS, filas), "text/csv; charset=utf-8"
    else:
        cols = [c for c in ex.COLUMNAS_TICKETS if c[0] in ex.COLUMNAS_PDF]
        contenido, tipo = ex.pdf("Reporte de tickets", subtitulo, [("Detalle", cols, filas)], empresa=ex.nombre_empresa(session)), "application/pdf"
    return Response(contenido, media_type=tipo, headers={"Content-Disposition": f'attachment; filename="{nombre}"'})


@router.get("/en-nombre/personas", response_model=list[PersonaEnNombre],
            summary="Personas a cuyo nombre puedo crear tickets (vacío si no estoy autorizado)")
def personas_en_nombre(ctx: Contexto = Depends(contexto), session: Session = DbSession):
    return [{"id": x.id, "nombre": x.nombre, "correo": x.correo, "area": x.area.nombre if x.area else None, "cargo": x.cargo}
            for x in TicketService(session).personas_en_nombre(ctx.usuario)]


@router.post("", response_model=s.TicketDetalle, status_code=201, summary="Crear ticket")
def crear(dto: s.TicketCrear, ctx: Contexto = Depends(requiere(Permiso.TICKET_CREAR)), session: Session = DbSession):
    svc = TicketService(session)
    t = svc.crear(dto, ctx)
    return _detalle(svc, t.id, ctx)


@router.post("/con-adjuntos", response_model=s.TicketDetalle, status_code=201,
             summary="Crear ticket con capturas de pantalla o archivos (multipart: `datos` = JSON del ticket, `archivos`)")
async def crear_con_adjuntos(datos: str = Form(..., description="JSON con los campos de TicketCrear"),
                             archivos: list[UploadFile] = File(default=[], description="Hasta 10 archivos; mismas reglas que los adjuntos del ticket"),
                             ctx: Contexto = Depends(requiere(Permiso.TICKET_CREAR)), session: Session = DbSession):
    try:
        dto = s.TicketCrear.model_validate(json.loads(datos))
    except ValueError:   # incluye ValidationError
        raise ReglaNegocio("Revise los datos del ticket: hay campos incompletos o no válidos.") from None
    archivos = [a for a in archivos if a.filename]
    # Lectura acotada: nunca más de lo permitido por archivo, ni más archivos de los permitidos (+1 para poder rechazar)
    limite = settings.ADJUNTOS_MAX_MB * 1024 * 1024 + 1
    leidos = [(a.filename or "captura.png", a.content_type or "", await a.read(limite)) for a in archivos[:MAX_ARCHIVOS_COMENTARIO + 1]]
    svc = TicketService(session)
    t = svc.crear_con_adjuntos(dto, ctx, leidos)
    return _detalle(svc, t.id, ctx)


@router.get("/{ticket_id}", response_model=s.TicketDetalle, summary="Detalle del ticket con comentarios, adjuntos e historial")
def detalle(ticket_id: int, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    return _detalle(TicketService(session), ticket_id, ctx)


@router.patch("/{ticket_id}", response_model=s.TicketDetalle, summary="Editar ticket")
def editar(ticket_id: int, dto: s.TicketEditar, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.editar(ticket_id, dto, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/asignar", response_model=s.TicketDetalle, summary="Asignar o reasignar responsable")
def asignar(ticket_id: int, dto: s.AsignarEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.asignar(ticket_id, dto, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/estado", response_model=s.TicketDetalle, summary="Cambiar estado")
def cambiar_estado(ticket_id: int, dto: s.EstadoEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.cambiar_estado(ticket_id, dto.estado, dto.comentario, ctx, solo_historial=dto.solo_historial)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/escalar", response_model=s.TicketDetalle, summary="Escalar ticket")
def escalar(ticket_id: int, dto: s.EscalarEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.escalar(ticket_id, dto, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/recordatorio", response_model=s.TicketDetalle, summary="Enviar ahora un recordatorio al solicitante (Pendiente Cliente)")
def recordatorio(ticket_id: int, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    from app.application.services.recordatorio_service import RecordatorioService

    RecordatorioService(session).enviar_ahora(ticket_id, ctx)
    return _detalle(TicketService(session), ticket_id, ctx)


@router.post("/{ticket_id}/cerrar", response_model=s.TicketDetalle, summary="Cerrar ticket (resuelve si aún no lo está)")
def cerrar(ticket_id: int, dto: s.CerrarEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.cerrar(ticket_id, dto.comentario, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/reabrir", response_model=s.TicketDetalle, summary="Reabrir ticket resuelto o cerrado")
def reabrir(ticket_id: int, dto: s.MotivoEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.reabrir(ticket_id, dto.motivo, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/comentarios", response_model=s.TicketDetalle, status_code=201, summary="Agregar comentario, nota interna o actividad")
def comentar(ticket_id: int, dto: s.ComentarioEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.comentar(ticket_id, dto, ctx)
    if dto.respuesta_rapida_id:
        RespuestasService(session).registrar_uso(dto.respuesta_rapida_id, ctx.usuario)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/comentarios/con-archivos", response_model=s.TicketDetalle, status_code=201,
             summary="Comentario con capturas de pantalla o archivos (multipart: `datos` = JSON del comentario, `archivos`)")
async def comentar_con_archivos(ticket_id: int, datos: str = Form(...), archivos: list[UploadFile] = File(default=[]),
                                ctx: Contexto = Depends(contexto), session: Session = DbSession):
    try:
        bruto = json.loads(datos)
    except ValueError:
        raise ReglaNegocio("Datos del comentario inválidos") from None
    # Con archivos el texto puede ir vacío: el servicio pone «Adjuntó N archivos»
    dto = s.ComentarioEntrada.model_validate({**bruto, "texto": (bruto.get("texto") or "").strip() or " "})
    limite = settings.ADJUNTOS_MAX_MB * 1024 * 1024 + 1
    leidos = [(a.filename or "captura.png", a.content_type or "", await a.read(limite)) for a in archivos]
    svc = TicketService(session)
    svc.comentar(ticket_id, dto, ctx, leidos)
    if dto.respuesta_rapida_id:
        RespuestasService(session).registrar_uso(dto.respuesta_rapida_id, ctx.usuario)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/encuesta", response_model=s.TicketDetalle, status_code=201,
             summary="Calificar la atención (solicitante, ticket resuelto): 1 a 5 estrellas y comentario; cierra el ticket")
def calificar(ticket_id: int, dto: s.EncuestaEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.calificar(ticket_id, dto.calificacion, dto.comentario, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.put("/{ticket_id}/copias", response_model=s.TicketDetalle, summary="Reemplazar la lista de personas en copia del ticket")
def copias(ticket_id: int, dto: s.CopiasEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.actualizar_copias(ticket_id, dto.correos, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/adjuntos", response_model=s.TicketDetalle, status_code=201, summary="Adjuntar archivo")
async def adjuntar(ticket_id: int, archivo: UploadFile = File(...), ctx: Contexto = Depends(contexto), session: Session = DbSession):
    contenido = await archivo.read(settings.ADJUNTOS_MAX_MB * 1024 * 1024 + 1)
    svc = TicketService(session)
    svc.adjuntar(ticket_id, archivo.filename or "archivo", archivo.content_type or "", contenido, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.get("/{ticket_id}/adjuntos/{adjunto_id}", summary="Descargar adjunto")
def descargar(ticket_id: int, adjunto_id: int, vista: bool = Query(False, description="Vista previa de una imagen (no cuenta como descarga)"),
              ctx: Contexto = Depends(contexto), session: Session = DbSession):
    a, ruta = TicketService(session).adjunto(ticket_id, adjunto_id, ctx, vista=vista)
    return FileResponse(ruta, media_type=mime_descarga(a.tipo_mime), filename=a.nombre_original, content_disposition_type="attachment")


@router.delete("/{ticket_id}/adjuntos/{adjunto_id}", response_model=s.TicketDetalle,
               summary="Eliminar adjunto (borrado lógico; queda en el Historial)")
def eliminar_adjunto(ticket_id: int, adjunto_id: int, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.eliminar_adjunto(ticket_id, adjunto_id, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.post("/{ticket_id}/excepcion-sla", response_model=s.TicketDetalle, summary="Registrar excepción de SLA (extensión o exclusión)")
def excepcion_sla(ticket_id: int, dto: s.ExcepcionSlaEntrada, ctx: Contexto = Depends(contexto), session: Session = DbSession):
    svc = TicketService(session)
    svc.excepcion_sla(ticket_id, dto, ctx)
    return _detalle(svc, ticket_id, ctx)


@router.delete("/{ticket_id}", response_model=s.Mensaje, summary="Eliminar ticket (borrado lógico)")
def eliminar(ticket_id: int, ctx: Contexto = Depends(requiere(Permiso.REGISTRO_ELIMINAR)), session: Session = DbSession):
    TicketService(session).eliminar(ticket_id, ctx)
    return {"mensaje": "Ticket eliminado"}


# ----------------------------------------------------------------------- IA
@router.post("/{ticket_id}/ia/respuesta", response_model=s.TextoSalida, summary="Respuesta sugerida por IA")
def ia_respuesta(ticket_id: int, ctx: Contexto = Depends(requiere(Permiso.IA_USAR)), session: Session = DbSession):
    t = TicketService(session).obtener(ticket_id, ctx.usuario)
    texto, proveedor = IaService(session).respuesta_sugerida(t, ctx.usuario.id)
    return {"texto": texto, "proveedor": proveedor}


@router.post("/{ticket_id}/ia/resumen", response_model=s.TextoSalida, summary="Resumen automático del ticket")
def ia_resumen(ticket_id: int, ctx: Contexto = Depends(requiere(Permiso.IA_USAR)), session: Session = DbSession):
    t = TicketService(session).obtener(ticket_id, ctx.usuario)
    texto, proveedor = IaService(session).resumen(t, ctx.usuario.id)
    return {"texto": texto, "proveedor": proveedor}


@router.get("/{ticket_id}/ia/riesgo", response_model=s.RiesgoSalida, summary="Riesgo de incumplimiento de SLA")
def ia_riesgo(ticket_id: int, ctx: Contexto = Depends(requiere(Permiso.IA_USAR)), session: Session = DbSession):
    t = TicketService(session).obtener(ticket_id, ctx.usuario)
    r, nivel, motivos = IaService(session).riesgo(t)
    return {"ticket_id": t.id, "numero": t.numero, "riesgo": r, "nivel": nivel, "motivos": motivos}
