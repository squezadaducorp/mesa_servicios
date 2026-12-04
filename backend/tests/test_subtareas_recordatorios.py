"""Subtareas a mano en el ticket, recordatorios de Pendiente Cliente y nombres legibles en el Historial."""
from datetime import timedelta

from app.application.services.recordatorio_service import RecordatorioService
from app.infrastructure.db import models as m
from app.infrastructure.db.session import SessionLocal
from tests.conftest import API
from tests.test_api import catalogo, crear_ticket


def _usuario(correo):
    with SessionLocal() as s:
        return s.query(m.Usuario).filter_by(correo=f"{correo}@aducorp.com.ec").one().id


def test_subtareas_por_licencia(client, como):
    analista, cliente = como("david.medina"), como("maria.andrade")
    t = crear_ticket(client, cliente)
    url = f"{API}/tickets/{t['id']}"
    assert "subtareas" in client.get(url, headers=analista).json()["acciones"]
    assert "subtareas" not in client.get(url, headers=cliente).json()["acciones"]
    # El solicitante no puede organizar subtareas
    r = client.post(f"{API}/servicios/tickets/{t['id']}/tareas", json={"titulo": "Licencia 1"}, headers=cliente)
    assert r.status_code == 403
    otra = _usuario("claudia.vasquez")
    for i, quien in ((1, None), (2, otra)):
        r = client.post(f"{API}/servicios/tickets/{t['id']}/tareas", json={"titulo": f"Licencia {i} – ARCSA", "responsable_id": quien}, headers=analista)
        assert r.status_code == 201, r.text
    d = client.get(url, headers=analista).json()
    tareas = d["servicio"]["tareas"]
    assert [x["titulo"] for x in tareas] == ["Licencia 1 – ARCSA", "Licencia 2 – ARCSA"]
    assert tareas[0]["responsable"] == "David Medina" and tareas[1]["responsable_id"] == otra
    # Quien recibe la subtarea ve el ticket y puede marcarla
    assert client.get(url, headers=como("claudia.vasquez")).status_code == 200
    r = client.post(f"{API}/servicios/tickets/{t['id']}/tareas/{tareas[1]['id']}", json={"lista": True}, headers=como("claudia.vasquez"))
    assert r.status_code == 200
    # Quitar una subtarea queda en el Historial
    assert client.delete(f"{API}/servicios/tickets/{t['id']}/tareas/{tareas[0]['id']}", headers=analista).status_code == 204
    hist = [h["detalle"] or "" for h in client.get(url, headers=analista).json()["historial"]]
    assert any("Subtarea agregada: Licencia 2" in x for x in hist) and any("Subtarea quitada: Licencia 1" in x for x in hist)


def test_historial_muestra_nombres_al_editar(client, como):
    analista = como("david.medina")
    t = crear_ticket(client, como("maria.andrade"))
    cat = catalogo(client, analista)
    c = next(x for x in cat["categorias"] if x["id"] == t["categoria"]["id"])
    otra = next(s for s in c["subcategorias"] if s["id"] != t["subcategoria"]["id"])
    prio = next(p for p in cat["prioridades"] if p["id"] != t["prioridad"]["id"])
    r = client.patch(f"{API}/tickets/{t['id']}", json={"subcategoria_id": otra["id"], "prioridad_id": prio["id"]}, headers=analista)
    assert r.status_code == 200, r.text
    ed = {h["campo"]: h for h in r.json()["historial"] if h["accion"] == "EDICION"}
    assert ed["Subcategoría"]["valor_anterior"] == t["subcategoria"]["nombre"] and ed["Subcategoría"]["valor_nuevo"] == otra["nombre"]
    assert ed["Prioridad"]["valor_nuevo"] == prio["nombre"]


def _atrasar(ticket_id, dias):
    with SessionLocal() as s:
        for h in s.query(m.TicketHistorial).filter_by(ticket_id=ticket_id):
            h.fecha -= timedelta(days=dias)
        s.commit()


def _procesar():
    with SessionLocal() as s:
        return RecordatorioService(s).procesar()


def test_tres_recordatorios_sin_cierre_automatico(client, como):
    cliente, analista = como("maria.andrade"), como("david.medina")
    t = crear_ticket(client, cliente)
    url = f"{API}/tickets/{t['id']}"
    client.post(f"{url}/estado", json={"estado": "EN_PROCESO", "comentario": "Inicio revisión"}, headers=analista)
    client.post(f"{url}/estado", json={"estado": "PENDIENTE_CLIENTE", "comentario": "Envíe la factura comercial"}, headers=analista)
    assert _procesar()["recordatorios"] == 0            # todavía no pasan 2 días laborables
    for n in (1, 2, 3):
        _atrasar(t["id"], 4)
        assert _procesar()["recordatorios"] == 1
        r = client.get(url, headers=analista).json()["recordatorios"]
        assert len(r["enviados"]) == n
    _atrasar(t["id"], 4)
    assert _procesar() == {"recordatorios": 0, "sin_respuesta": 1}
    d = client.get(url, headers=analista).json()
    assert d["estado"] == "PENDIENTE_CLIENTE" and d["recordatorios"]["sin_respuesta"] is True   # no se cierra solo
    with SessionLocal() as s:
        plantillas = [c.plantilla for c in s.query(m.ColaCorreo).filter_by(ticket_id=t["id"]) if (c.plantilla or "").startswith("RECORDATORIO")]
    assert plantillas == ["RECORDATORIO_PENDIENTE", "RECORDATORIO_PENDIENTE", "RECORDATORIO_FINAL"]
    # El solicitante responde: vuelve a atención y se acaban los recordatorios
    r = client.post(f"{url}/comentarios", json={"texto": "Adjunto la factura"}, headers=cliente)
    assert r.json()["estado"] == "EN_PROCESO" and r.json()["recordatorios"] is None


def test_recordatorio_manual(client, como):
    cliente, analista = como("maria.andrade"), como("david.medina")
    t = crear_ticket(client, cliente)
    url = f"{API}/tickets/{t['id']}"
    assert client.post(f"{url}/recordatorio", headers=analista).status_code == 422   # no está en Pendiente Cliente
    client.post(f"{url}/estado", json={"estado": "EN_PROCESO", "comentario": "Inicio revisión"}, headers=analista)
    client.post(f"{url}/estado", json={"estado": "PENDIENTE_CLIENTE", "comentario": "Envíe la factura"}, headers=analista)
    r = client.post(f"{url}/recordatorio", headers=analista)
    assert r.status_code == 200 and r.json()["recordatorios"]["enviados"][0]["manual"] is True
    assert client.post(f"{url}/recordatorio", headers=cliente).status_code in (403, 422)


def test_formato_en_comentarios():
    from app.application.formato import a_html, sin_formato

    assert a_html("[b]Hola[/b] <script>") == "<b>Hola</b> &lt;script&gt;"
    assert a_html("[color=#C62828]urgente[/color] y [i]sin cerrar") == '<span style="color:#C62828">urgente</span> y <i>sin cerrar</i>'
    assert a_html("[b][i]x[/b]y[/i]") == "<b><i>x</i></b><i>y</i>"
    assert a_html("[color=red]no[/color]") == "[color=red]no"   # color no válido: queda como texto
    assert sin_formato("[b]Falta[/b] la [u]factura[/u]") == "Falta la factura"
