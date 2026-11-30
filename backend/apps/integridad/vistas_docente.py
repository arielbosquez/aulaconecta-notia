"""Alertas de una evaluación (CU-12): ``GET docente/evaluaciones/{id}/alertas``.

Los eventos de integridad no acusan a nadie: el docente los revisa junto con
lo que vio en la sala (sección 2, limitaciones aceptadas). Aquí se resumen
por intento, con los que aún no revisó primero, junto con los avisos que los
alumnos dejaron (sin texto libre, CU-08).
"""

from django.db.models import Count, Max, Q
from django.utils import timezone
from rest_framework.response import Response

from apps.academico.vistas_docente import (
    VistaDocente,
    evaluacion_del_docente,
    evaluacion_para_docente,
    nombre_de,
)
from apps.rendicion.models import Intento

from .models import TIPOS_DE_ALERTA, EstadoSolicitud, EventoIntegridad, SolicitudAlumno

# Una evaluación tiene a lo más un curso de alumnos; el tope deja margen.
MAXIMO_INTENTOS = 200
MAXIMO_AVISOS = 200


class VistaAlertas(VistaDocente):
    def get(self, request, evaluacion_id):
        evaluacion = evaluacion_del_docente(request, evaluacion_id)
        ahora = timezone.now()
        es_alerta = Q(eventos__tipo__in=TIPOS_DE_ALERTA)
        intentos = list(
            Intento.objects.filter(evaluacion=evaluacion)
            .select_related("alumno")
            .annotate(
                alertas=Count("eventos", filter=es_alerta),
                sin_revisar=Count("eventos", filter=es_alerta & Q(eventos__revisado=False)),
                ultima=Max("eventos__registrado_en", filter=es_alerta),
            )
            .order_by("-sin_revisar", "-alertas", "alumno__apellidos", "alumno__nombres")[
                :MAXIMO_INTENTOS
            ]
        )
        por_tipo: dict = {}
        for fila in (
            EventoIntegridad.objects.filter(
                intento__evaluacion=evaluacion, tipo__in=TIPOS_DE_ALERTA
            )
            .values("intento_id", "tipo")
            .annotate(n=Count("id"))
        ):
            por_tipo.setdefault(fila["intento_id"], {})[fila["tipo"]] = fila["n"]

        avisos = (
            SolicitudAlumno.objects.filter(evaluacion=evaluacion, estado=EstadoSolicitud.PENDIENTE)
            .select_related("alumno")
            .order_by("creada_en")[:MAXIMO_AVISOS]
        )
        return Response(
            {
                "evaluacion": evaluacion_para_docente(evaluacion, ahora),
                "intentos": [
                    {
                        "id": str(intento.id),
                        "alumno": nombre_de(intento.alumno),
                        "estado": intento.estado,
                        "modalidad": intento.modalidad,
                        "iniciado_en": intento.iniciado_en,
                        "finalizado_en": intento.finalizado_en,
                        "reabierto_en": intento.reabierto_en,
                        "alertas": intento.alertas,
                        "alertas_sin_revisar": intento.sin_revisar,
                        "ultima_alerta": intento.ultima,
                        "por_tipo": por_tipo.get(intento.id, {}),
                    }
                    for intento in intentos
                ],
                "avisos": [
                    {
                        "id": str(aviso.id),
                        "alumno": nombre_de(aviso.alumno),
                        "tipo": aviso.tipo,
                        "creado_en": aviso.creada_en,
                    }
                    for aviso in avisos
                ],
            }
        )
