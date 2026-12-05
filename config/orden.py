from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter


class OrdenConDesempate(OrderingFilter):
    """?ordering=campo (ascendente) o ?ordering=-campo (descendente); varios separados por coma.

    Cada ViewSet declara `ordering_fields` (atributos permitidos) y `ordering` (orden predeterminado).
    `alias_orden` traduce el nombre que ve el cliente al campo real (ej. "fecha" → "fecha_hora").
    Siempre se agrega el id al final como desempate estable, en la misma dirección que el primer campo,
    para que ninguna fila se repita ni se salte entre páginas. Un atributo no permitido responde 400.
    """

    ordering_description = "Atributo para ordenar; con '-' delante es descendente. Ej: nombre, -id."

    def get_ordering(self, request, queryset, view):
        params = request.query_params.get(self.ordering_param)
        alias = getattr(view, "alias_orden", {})
        if params:
            pedidos = [p.strip() for p in params.split(",") if p.strip()]
            permitidos = self.permitidos(view)
            malos = [p for p in pedidos if p.lstrip("-") not in permitidos]
            if malos:
                raise ValidationError({self.ordering_param: (
                    f"No se puede ordenar por {', '.join(malos)}. Usa: {', '.join(sorted(permitidos))} "
                    "(con '-' delante para descendente).")})
            orden = [("-" if p.startswith("-") else "") + alias.get(p.lstrip("-"), p.lstrip("-")) for p in pedidos]
        else:
            orden = list(getattr(view, "ordering", None) or ["id"])
        return self.con_desempate(orden)

    @staticmethod
    def permitidos(view):
        return set(getattr(view, "ordering_fields", None) or ["id"]) | set(getattr(view, "alias_orden", {}))

    @staticmethod
    def con_desempate(orden):
        if any(c.lstrip("-") in ("id", "pk") for c in orden):
            return orden
        return orden + ["-id" if orden and orden[0].startswith("-") else "id"]
