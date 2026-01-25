Escalado y 'tap_reveals'

- `tap_reveals` se almacena actualmente como un campo dentro de cada documento `post`. Si muchos usuarios realizan "Tap" sobre el mismo post, ese array puede crecer sin control y afectar al rendimiento de la escritura/lectura.
- Recomendación: migrar a una colección separada `post_reveals` (documentos por usuario+post) o una estructura de contadores/ventana temporal. Esto permite paginar, purgar revelaciones antiguas y aplicar TTL/limpieza.
- Alternativa ligera: limitar la longitud de `tap_reveals` por post (ej. 1000 entradas) y mantener un mecanismo de compactación que agregue y resuma entradas antiguas en un contador.
- Nota de implementación: si se migra, actualizar endpoints `/api/posts/<id>/tap` y `/api/posts/<id>/view` para escribir/leer desde la nueva colección y conservar el contador `reveal_count` en `posts` para lecturas rápidas.
