"""Los reportes no pueden saltear contratos a nombre de un precliente (contratos 1075 y 1000)."""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

from pony.orm import db_session

from src.models import EstadoProducto, OrdenTrabajo, Producto, Roles
from src.schemas import FirmanteContratoSchema
from src.services.orden_trabajo_services import OrdenTrabajoServices
from src.services.reportes_services import ReportesServices
from tests.factories import seed_base_world
from tests.test_firmante_contrato import _crear_orden_pagada, _crear_orden_pagada_precliente

DEVUELVE = date(2035, 4, 17)  # la del precliente de test_firmante_contrato


def _contrato_precliente(w):
    oid, pc_id = _crear_orden_pagada_precliente(w)
    res = OrdenTrabajoServices().registrar_contrato_generado(
        oid,
        firmante=FirmanteContratoSchema(
            nombre="Firmante Test", dni="30111222", direccion="Calle 1"
        ),
        usuario=SimpleNamespace(id=w.usuario.id, rol=Roles.ADMIN),
    )
    return oid, pc_id, res["data"]["numero_contrato"]


def _no_devolvieron(w, hasta):
    filas = ReportesServices().obtener_no_devolvieron(
        fecha_hasta=hasta, sucursal_id=w.sucursal_id
    )
    return {f["orden_id"]: f for f in filas}


def test_no_devolvieron_incluye_contrato_de_precliente_con_su_numero():
    w = seed_base_world()
    oid, pc_id, numero = _contrato_precliente(w)

    fila = _no_devolvieron(w, DEVUELVE + timedelta(days=7))[oid]

    assert fila["numero_contrato"] == numero
    assert fila["cliente_nombre"] == "Pre Cliente"
    assert fila["cliente_celular"] == "5491100110011"
    assert fila["cliente_id"] is None
    assert fila["precliente_id"] == pc_id
    assert fila["dias_retraso"] == 7


def test_no_devolvieron_precliente_no_sale_antes_de_vencer_ni_si_ya_devolvio():
    w = seed_base_world()
    oid, _, _ = _contrato_precliente(w)
    assert oid not in _no_devolvieron(w, DEVUELVE)

    OrdenTrabajoServices().completar_devolucion(oid, w.usuario.id, destino="SALON")
    assert oid not in _no_devolvieron(w, DEVUELVE + timedelta(days=7))


def test_no_devolvieron_cliente_comun_sigue_igual():
    w = seed_base_world()
    oid = _crear_orden_pagada(w)
    OrdenTrabajoServices().registrar_contrato_generado(
        oid, usuario=SimpleNamespace(id=w.usuario.id, rol=Roles.ADMIN)
    )
    fila = _no_devolvieron(w, date(2035, 3, 20))[oid]
    with db_session:
        c = OrdenTrabajo[oid].presupuesto.cliente
        assert fila["cliente_id"] == c.id
        assert fila["cliente_nombre"] == f"{c.nombre} {c.apellido}"
        assert fila["cliente_dni"] == c.dni


def test_productos_criticos_armado_incluye_precliente():
    w = seed_base_world()
    oid, _ = _crear_orden_pagada_precliente(w)
    with db_session:
        Producto[w.producto_a.id].estado = EstadoProducto.LAVANDERIA

    filas = ReportesServices().obtener_productos_criticos_armado(
        fecha_desde=date(2035, 4, 8), fecha_hasta=date(2035, 4, 12), sucursal_id=w.sucursal_id
    )
    fila = next(f for f in filas if f["orden_id"] == oid)
    assert fila["cliente_nombre"] == "Pre Cliente"
