from rest_framework.pagination import PageNumberPagination


class PaginacionHistorial(PageNumberPagination):
    """10 por página. ?page=2 para la siguiente; ?page_size=25 para cambiar el tamaño (máximo 100)."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
