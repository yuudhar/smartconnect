from rest_framework.pagination import PageNumberPagination


class Paginacion(PageNumberPagination):
    """Paginación de todos los listados de la API.

    10 por página. ?page=2 para la siguiente; ?page_size=25 para cambiar el tamaño (máximo 100).
    Respuesta: {"count": total, "next": url o null, "previous": url o null, "results": [...]}.
    """

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100


PaginacionHistorial = Paginacion    # nombre anterior (clase 4), se mantiene por compatibilidad
