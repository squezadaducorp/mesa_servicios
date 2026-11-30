"""Horarios por sucursal y turno de almuerzo (24)."""
from datetime import date, datetime, timedelta

from sqlalchemy import select

from app.application.services.sla_service import cargar_calendario, invalidar_calendario
from app.infrastructure.db import models as m
from app.infrastructure.db.session import SessionLocal
from tests.conftest import API
from tests.test_api import catalogo, crear_ticket

GYE, Q1, Q2 = "Guayaquil (almuerzo 13:00-14:00)", "Quito turno 1 (almuerzo 12:30-13:30)", "Quito turno 2 (almuerzo 13:30-14:30)"
LUNES = date(2026, 12, 7)


def utc(h: int, mi: int = 0) -> datetime:   # hora local de Ecuador (UTC-5) del lunes 7-dic → UTC naive
    return datetime(2026, 12, 7, h, mi) + timedelta(hours=5)


def horarios(client, h) -> dict[str, dict]:
    r = client.get(f"{API}/admin/sla/horarios", headers=h)
    assert r.status_code == 200, r.text
    return {x["nombre"]: x for x in r.json()}


def test_jornadas_descuentan_su_almuerzo(db):
    with SessionLocal() as s:
        ids = {h.nombre: h.id for h in s.scalars(select(m.HorarioLaboral))}
        gye, q1, q2 = (cargar_calendario(s, ids[n]) for n in (GYE, Q1, Q2))
        pred = cargar_calendario(s)
    # 07:30-09:00: Guayaquil entra a las 08:00, Quito a las 08:30
    assert gye.minutos_laborables(utc(7, 30), utc(9)) == 60
    assert q1.minutos_laborables(utc(7, 30), utc(9)) == 30
    # 12:00-14:00: cada uno descuenta su propio almuerzo
    assert gye.minutos_laborables(utc(12), utc(14)) == 60      # 12-13
    assert q1.minutos_laborables(utc(12), utc(14)) == 60       # 12:00-12:30 y 13:30-14:00
    assert q2.minutos_laborables(utc(12), utc(14)) == 90       # 12:00-13:30
    assert pred.minutos_laborables(utc(12), utc(14)) == 60
    # Jornada completa: 8 h en todas
    for cal in (gye, q1, q2):
        assert cal.minutos_laborables(utc(0), utc(23)) == 480
    # Guayaquil termina a las 17:00
    assert gye.minutos_laborables(utc(17), utc(17, 30)) == 0 and q1.minutos_laborables(utc(17), utc(17, 30)) == 30


def test_feriado_solo_de_una_sucursal(client, como):
    h = como("admin")
    r = client.post(f"{API}/admin/sla/calendario", json={"fecha": str(LUNES), "tipo": "FERIADO", "descripcion": "Fundación de Quito (prueba)",
                                                         "sucursal": "Quito"}, headers=h)
    assert r.status_code == 201, r.text
    assert r.json()["sucursal"] == "Quito"
    assert client.post(f"{API}/admin/sla/calendario", json={"fecha": str(LUNES), "tipo": "FERIADO", "descripcion": "x", "sucursal": "Cuenca"},
                       headers=h).status_code == 422
    with SessionLocal() as s:
        ids = {x.nombre: x.id for x in s.scalars(select(m.HorarioLaboral))}
        assert cargar_calendario(s, ids[Q1]).minutos_laborables(utc(0), utc(23)) == 0
        assert cargar_calendario(s, ids[Q2]).minutos_laborables(utc(0), utc(23)) == 0
        assert cargar_calendario(s, ids[GYE]).minutos_laborables(utc(0), utc(23)) == 480


def test_administrar_horarios(client, como):
    h = como("admin")
    hs = horarios(client, h)
    assert {GYE, Q1, Q2} <= set(hs) and hs[GYE]["sucursal"] == "Guayaquil"
    assert next(x for x in hs.values() if x["es_predeterminado"])["nombre"] == "Horario ADUCORP"
    assert client.get(f"{API}/admin/sla/sucursales", headers=h).json() == ["Guayaquil", "Quito", "Tababela"]
    tramos = [{"dia_semana": d, "hora_inicio": "08:00", "hora_fin": "16:00"} for d in range(1, 6)]
    r = client.post(f"{API}/admin/sla/horarios", json={"nombre": "Tababela corrido", "sucursal": "Tababela", "tramos": tramos}, headers=h)
    assert r.status_code == 201, r.text
    nuevo = r.json()
    assert client.post(f"{API}/admin/sla/horarios", json={"nombre": "Tababela corrido", "tramos": tramos}, headers=h).status_code == 409
    malo = [{"dia_semana": 1, "hora_inicio": "10:00", "hora_fin": "09:00"}]
    assert client.put(f"{API}/admin/sla/horarios/{nuevo['id']}", json={"nombre": "X", "tramos": malo}, headers=h).status_code == 422
    # Marcar como predeterminado desmarca el anterior
    r = client.put(f"{API}/admin/sla/horarios/{nuevo['id']}", json={**nuevo, "es_predeterminado": True}, headers=h)
    assert r.status_code == 200 and r.json()["es_predeterminado"]
    assert [x["nombre"] for x in horarios(client, h).values() if x["es_predeterminado"]] == ["Tababela corrido"]
    assert client.delete(f"{API}/admin/sla/horarios/{nuevo['id']}", headers=h).status_code == 422
    # Un horario con personas asignadas no se puede quitar
    u = next(x for x in client.get(f"{API}/admin/usuarios", params={"texto": "david"}, headers=h).json()["items"])
    assert client.patch(f"{API}/admin/usuarios/{u['id']}", json={"sucursal": "Guayaquil", "horario_id": hs[GYE]["id"]}, headers=h).status_code == 200
    assert horarios(client, h)[GYE]["usuarios"] == 1
    assert client.delete(f"{API}/admin/sla/horarios/{hs[GYE]['id']}", headers=h).status_code == 422
    assert client.delete(f"{API}/admin/sla/horarios/{hs[Q2]['id']}", headers=h).status_code == 200
    assert Q2 not in horarios(client, h)
    # Un analista no administra horarios
    assert client.get(f"{API}/admin/sla/horarios", headers=como("denisse.quinga")).status_code == 403


def test_sucursal_y_horario_del_usuario(client, como):
    h = como("admin")
    hs = horarios(client, h)
    r = client.post(f"{API}/admin/usuarios", json={"nombre": "Ana Quito", "correo": "ana.quito@aducorp.com.ec", "rol_id": 1,
                                                   "sucursal": "Quito", "horario_id": hs[Q2]["id"]}, headers=h)
    assert r.status_code == 201, r.text
    u = r.json()["usuario"]
    assert u["sucursal"] == "Quito" and u["horario_id"] == hs[Q2]["id"]
    assert client.patch(f"{API}/admin/usuarios/{u['id']}", json={"sucursal": "Cuenca"}, headers=h).status_code == 422
    assert client.patch(f"{API}/admin/usuarios/{u['id']}", json={"horario_id": 99999}, headers=h).status_code == 422
    r = client.patch(f"{API}/admin/usuarios/{u['id']}", json={"sucursal": "Guayaquil", "horario_id": hs[GYE]["id"]}, headers=h)
    assert r.json()["sucursal"] == "Guayaquil" and r.json()["horario_id"] == hs[GYE]["id"]
    r = client.patch(f"{API}/admin/usuarios/{u['id']}", json={"sucursal": "", "horario_id": None}, headers=h)
    assert r.json()["sucursal"] is None and r.json()["horario_id"] is None


def test_sla_corre_con_la_jornada_del_responsable(client, como):
    h = como("admin")
    hs = horarios(client, h)
    with SessionLocal() as s:
        david = s.scalar(select(m.Usuario).where(m.Usuario.nombre == "David Medina"))
        david.sucursal, david.horario_id = "Guayaquil", hs[GYE]["id"]
        s.commit()
    invalidar_calendario()
    t = crear_ticket(client, como("maria.andrade"))
    assert t["responsable"]["nombre"] == "David Medina"
    with SessionLocal() as s:
        assert s.get(m.Ticket, t["id"]).horario_id == hs[GYE]["id"]
    # Al reasignar a alguien sin jornada propia, el reloj pasa al horario predeterminado
    juan = next(u for u in catalogo(client, h)["responsables"] if u["nombre"] == "Juan Manuel Villamar")
    r = client.post(f"{API}/tickets/{t['id']}/asignar", json={"responsable_id": juan["id"], "motivo": "Tema legal"}, headers=como("supervisor.tecnico"))
    assert r.status_code == 200, r.text
    with SessionLocal() as s:
        assert s.get(m.Ticket, t["id"]).horario_id is None
