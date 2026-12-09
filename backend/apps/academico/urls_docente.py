from django.urls import path

from . import vistas_docente

urlpatterns = [
    path("cursos", vistas_docente.VistaCursos.as_view(), name="docente-cursos"),
]
