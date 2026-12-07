"""Reservas a futuro: se pica el código y se ve quién lo tiene reservado de hoy en adelante."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from fastapi import HTTPException
from pony.orm import db_session

from src.models import OrdenTrabajo, Presupuesto
from src.schemas import ItemPresupuestoIn, PresupuestoCreate
from src.services.orden_trabajo_services import OrdenTrabajoServices
from src.services.presupuestos_services import PresupuestosServices
from src.services.reportes_services import ReportesServices
from tests.factories import fake_current_user, seed_base_world

HOY = date(2036, 12, 7)


def _reservar(w, retiro: date) -> int:
    out = PresupuestosServices().crear_presupuesto(
        PresupuestoCreate(
            cliente_id=w.cliente.id,
            fecha_evento=retiro + timedelta(days=3),
            fecha_retiro=retiro,
            fecha_devolucion=retiro + timedelta(days=4),
            categoria_evento="Casamiento",
            nombre_agasajado="X",
            lugar_evento="Salón",
            observaciones="",
            items=[
                ItemPresupuestoIn(
                    producto_id=w.producto_a.id,
                    cantidad=1,
                    precio_unitario=100.0,
                    subtotal=100.0,
                )
            ],
        ),
        fake_current_user(w.usuario.id),
    )
    OrdenTrabajoServices().crear_orden_trabajo(
        presupuesto_id=out["data"]["id"],
        seña_pagada=50.0,
        payment_method="EFECTIVO",
        usuario_id=w.usuario.id,
        cuenta_destino_id=w.cuenta_destino.id,
    )
    with db_session:
        return Presupuesto.get(id=out["data"]["id"]).orden_trabajo.id


def test_lista_las_reservas_de_hoy_en_adelante_ordenadas_por_retiro():
    w = seed_base_world()
    vieja = _reservar(w, HOY - timedelta(days=30))
    lejana = _reservar(w, HOY + timedelta(days=40))
    cercana = _reservar(w, HOY + timedelta(days=10))

    datos = ReportesServices().obtener_reservas_futuras_producto(_codigo(w), desde=HOY)

    ordenes = [r["orden_id"] for r in datos["reservas"]]
    assert ordenes == [cercana, lejana]
    assert vieja not in ordenes
    primera = datos["reservas"][0]
    assert primera["fecha_retiro"] == (HOY + timedelta(days=10)).isoformat()
    assert primera["fecha_evento"] == (HOY + timedelta(days=13)).isoformat()
    assert primera["fecha_devolucion"] == (HOY + timedelta(days=14)).isoformat()
    assert primera["cliente_nombre"]


def test_la_que_se_esta_usando_hoy_tambien_entra():
    w = seed_base_world()
    en_uso = _reservar(w, HOY - timedelta(days=2))  # devuelve HOY + 2
    datos = ReportesServices().obtener_reservas_futuras_producto(_codigo(w), desde=HOY)
    assert [r["orden_id"] for r in datos["reservas"]] == [en_uso]


def test_orden_cancelada_no_cuenta():
    w = seed_base_world()
    oid = _reservar(w, HOY + timedelta(days=5))
    with db_session:
        OrdenTrabajo[oid].estado = "Cancelada"
    datos = ReportesServices().obtener_reservas_futuras_producto(_codigo(w), desde=HOY)
    assert datos["reservas"] == []


def test_codigo_inexistente_da_404():
    with pytest.raises(HTTPException) as exc:
        ReportesServices().obtener_reservas_futuras_producto("NO-EXISTE-123", desde=HOY)
    assert exc.value.status_code == 404


def _codigo(w) -> str:
    from src.models import Producto

    with db_session:
        return Producto[w.producto_a.id].codigo_barra
