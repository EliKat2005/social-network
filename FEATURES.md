# 🚀 Social Network V11 - Funcionalidades Implementadas

## ✅ Nivel 1: El Núcleo Social (Infraestructura Vital)

### 🔗 Sistema de Relaciones (Seguir vs. Amigos)
- **Seguir (Follow)**: Relación unidireccional para ver contenido de usuarios interesantes
  - Endpoint: `POST /api/follow` (seguir)
  - Endpoint: `DELETE /api/follow` (dejar de seguir)
  - Los seguidores se almacenan en el array `followers` del usuario
  - Los usuarios a los que sigues se almacenan en tu array `following`

- **Amigos (Friend)**: Relación bidireccional (Follow mutuo)
  - Necesario para ver contenido con visibilidad "Solo Amigos"
  - Se establece mediante aceptación de solicitud de amistad
  - Los amigos se almacenan en el array `friends` del usuario

### 📝 Gestión de Solicitudes de Amistad
- **Enviar solicitud**: `POST /api/friends/request`
  - Para perfiles privados, el follow automáticamente crea una solicitud
  - Evita solicitudes duplicadas
- **Aceptar solicitud**: `POST /api/friends/accept`
  - Convierte a ambos usuarios en amigos
  - Remueve la solicitud pendiente
- **Rechazar solicitud**: `POST /api/friends/reject`
  - Simplemente elimina la solicitud sin crear la relación

### 👤 Visualización de Perfiles Ajenos
- **Ver perfil**: `GET /api/profile/<username>`
  - Muestra información completa del usuario (sin password)
  - Estadísticas: reputación, rachas, inventario, seguidores, amigos
  - Tags de interés para el sistema de recomendación
  
- **Ver posts del perfil**: `GET /api/profile/<username>/posts`
  - Respeta las reglas de privacidad
  - Solo muestra posts que el solicitante tiene permiso de ver
  - Incluye información de locked/reveal_progress para Time Capsules

- **Ver seguidores**: `GET /api/profile/<username>/followers`
  - Los seguidores privados aparecen como "Anónimo" (a menos que sean amigos)

### ❤️ Interacción Básica (Likes)
- **Like**: `POST /api/posts/<post_id>/like`
  - Persistencia garantizada en MongoDB
  - Previene likes duplicados con `$addToSet`
  - Incrementa reputación del autor del post (+2 RP)
  - Incrementa contador de likes atómicamente
  
- **Unlike**: `DELETE /api/posts/<post_id>/like`
  - Remueve el like del usuario
  - Decrementa contador de likes
  - Garantiza que likes no sea negativo

---

## 🛡️ Nivel 2: Privacidad y Lógica de Negocio (El Sello V11)

### 🔒 Lógica de Privacidad "Militar"

#### Perfil Privado (`is_private: true`)
- **Seguir a un perfil privado**: Automáticamente envía solicitud de amistad
  - No se puede seguir directamente
  - Requiere aceptación del dueño del perfil
  
- **Contenido oculto**: Todo el contenido está oculto hasta que la solicitud sea aceptada
  - Intento de acceso devuelve `403 Forbidden`
  - Solo amigos y el propietario pueden ver posts

#### Seguidor Anónimo
- **Privacidad bidireccional**: Si un usuario privado sigue a uno público, aparece como "Anónimo" en la lista de seguidores
- **Revelación gradual**: Se revela el username cuando se convierten en amigos

#### Visibilidad por Post
Cada post tiene 3 niveles de visibilidad:
- **`public`**: Visible para todos (incluso usuarios no autenticados)
- **`friends`**: Solo visible para amigos del autor
- **`private`**: Solo visible para el autor

### 📱 Filtrado del Feed (El Algoritmo Básico)

#### Feed "Para Ti" (For You) - `GET /api/feed/for-you`
**Algoritmo de Scoring:**
```
Score = Likes + (Tag Interest Boost) + (Recency Boost)

- Likes: Cantidad directa de likes
- Tag Interest Boost: +5 por cada tag que el usuario haya consumido antes
  - Ponderado por la cantidad de veces que ha interactuado con ese tag
- Recency Boost: +2 para posts de menos de 24 horas
  - Decrece linealmente según la edad del post
```

**Tracking Automático:**
- Cada visualización de post actualiza `tags_interest` del usuario
- El campo `tags_interest` es un mapa: `{tag: count}`
- Se usa para personalizar el feed automáticamente

#### Feed "Amigos" - `GET /api/feed/friends`
- Solo muestra contenido de tu círculo de amigos
- Respeta visibilidad (public + friends)
- Ordenado por fecha de creación (más recientes primero)

### 💬 Comentarios
- **Agregar comentario**: `POST /api/posts/<post_id>/comments`
  - Requiere autenticación
  - Respeta permisos de visualización del post
  - Almacena: usuario, texto, timestamp
  
- **Listar comentarios**: `GET /api/posts/<post_id>/comments`
  - Ordenados cronológicamente
  - No requiere autenticación (si puedes ver el post, puedes ver comentarios)

---

## 🎮 Nivel 3: Gamificación y Retención (El Enganche)

### 🔥 Motor de Rachas (Streaks)

**Sistema de Check Diario:**
```javascript
streak: {
  days: <número>,           // Días consecutivos
  last_active: <datetime>,  // Última actividad
  frozen: <boolean>         // Protegido por Lifesaver
}
```

**Lógica en el Login:**
1. **Primer login del día** (+3 RP)
   - Si `delta_days == 1` o `(delta_days > 1 && frozen)`: Continúa racha
   - Si `delta_days > 1 && !frozen`: Rompe racha, reinicia a 1
   - Si `delta_days == 0`: Ya logueado hoy, no cambia nada

2. **Recompensas cada 7 días:**
   - +1 Cofre
   - +1 Lifesaver (para proteger racha futura)

**Colores del Fuego:**
- 🟠 **Naranja**: 0-3 días
- 🔵 **Azul**: 4-9 días
- 🟣 **Violeta**: 10+ días

### 🏆 Sistema de Reputación (Karma)

**Ganar Puntos:**
- Login diario con racha: +3 RP
- Crear post: +5 RP
- Recibir like: +2 RP

**Perder Puntos:**
- Eliminar post: -5 RP
- (Sistema preparado para penalizaciones por reportes)

**Rango inicial:** 100 RP
**Protección:** La reputación nunca baja de 0

### 🎁 Economía Virtual (Inventario)

```javascript
inventory: {
  chests: <número>,      // Cofres ganados cada 7 días
  skins: [<array>],      // Skins disponibles (default: "default")
  lifesavers: <número>   // Items para congelar racha
}
```

**Lifesaver (Salvavidas):**
- `POST /api/streak/use-lifesaver`
- Consume 1 lifesaver del inventario
- Marca `streak.frozen = true`
- Protege de romper racha en el próximo día perdido
- Se resetea automáticamente después de usarse

---

## ✨ Nivel 4: Innovación "Killer Features" (El Factor Wow)

### ⏳ Time Capsule (Cápsula del Tiempo)

**Concepto:** Posts que se desbloquean en el futuro

**Crear Time Capsule:**
```json
POST /api/posts
{
  "video_url": "...",
  "content": "...",
  "unlock_at": "2026-12-31T23:59:59Z",  // ISO 8601 datetime
  "pieces": 100,                         // Número de piezas (default: 100)
  "visibility": "public"
}
```

**Estructura en BD:**
```javascript
{
  unlock_at: <datetime>,           // Fecha de desbloqueo
  pieces: 100,                     // Total de piezas
  tap_reveals: {                   // Mapa de progreso por usuario
    "<user_id>": [0, 5, 12, ...],  // Índices de piezas reveladas
    "<user_id2>": [1, 3, 7, ...]
  }
}
```

### 👆 Mecánica "Tap Tap"

**Endpoint:** `POST /api/posts/<post_id>/tap`

**Funcionamiento:**
1. Usuario "golpea" el post bloqueado
2. El servidor revela 5 piezas aleatorias (o las que queden)
3. El progreso se guarda por usuario
4. Devuelve: `{newly_revealed: [indices], percent: <0-100>}`

**Características:**
- **Progreso individual**: Cada usuario tiene su propio progreso
- **Persistencia**: El progreso se guarda en MongoDB
- **Completitud**: Al llegar a 100%, el post queda totalmente revelado
- **Gamificación**: Genera expectativa y engagement

**Visualización en Feed:**
- Posts bloqueados muestran indicador de "🔒 Time Capsule"
- Barra de progreso personalizada por usuario
- Botón "Tap Tap" interactivo
- Actualización en tiempo real del porcentaje

### 🏷️ Tags Inteligentes y Recomendación

**Tracking Automático:**
- `POST /api/posts/<post_id>/view` (llamada automática al ver un post)
- Incrementa contadores en `tags_interest` del usuario
- Ejemplo: `{tags_interest: {humor: 5, tech: 12, music: 3}}`

**Uso en Recomendación:**
- El feed "For You" pondera posts según tags consumidos
- Peso: `tag_interest_value * 5` puntos adicionales por tag coincidente
- Aprendizaje continuo: mientras más consumes un tag, más se refuerza

**Beneficios:**
- Sistema de recomendación sin ML complejo
- Personalización automática
- Escalable con MongoDB (queries eficientes)

---

## 🔧 Endpoints Adicionales

### Autenticación
- `POST /register` - Crear cuenta
- `POST /login` - Iniciar sesión (devuelve JWT)

### Posts
- `POST /api/posts` - Crear post
- `GET /api/posts` - Obtener feed público/personalizado
- `PUT /api/posts/<id>` - Editar post (solo autor)
- `DELETE /api/posts/<id>` - Eliminar post (solo autor)

### Utilidades
- `GET /health` - Health check (verifica DB latency)
- `POST /api/posts/<id>/view` - Trackear visualización

---

## 🎯 Características Técnicas

### Seguridad
- **JWT** para autenticación stateless
- **Bcrypt** para hash de contraseñas
- **Pydantic** para validación de payloads
- **Manejo centralizado de errores** con códigos HTTP apropiados

### Base de Datos
- **MongoDB** con PyMongo
- **Índices optimizados**: email, username, created_at, visibility
- **Operaciones atómicas**: `$addToSet`, `$inc`, `$pull`
- **Schema V2**: Gamificación integrada en el schema

### Escalabilidad
- Límite en `liked_by` array (MAX_LIKED_BY = 10000)
- Documentación de mejoras futuras en `docs/tap_reveals.md`
- Preparado para migrar a colecciones separadas si escala

---

## 🧪 Testing

### E2E Tests (`scripts/e2e_tests.py`)
✅ Registro y Login  
✅ Creación de posts  
✅ Likes y prevención de duplicados  
✅ Comentarios  
✅ Privacidad (perfiles privados + solicitudes de amistad)  
✅ Time Capsules y Tap Tap  
✅ Visualización de perfiles  

### Health Check (`scripts/health_check.py`)
✅ Verificación de conectividad con MongoDB  
✅ Medición de latencia de BD  

---

## 🎨 Frontend

### Páginas
- **`/`** - Feed principal (scroll estilo TikTok)
- **`/login-page`** - Página de login
- **`/register-page`** - Página de registro
- **`/profile`** - Perfil personal con gamificación

### Características UI
- **Scroll Snap** para experiencia tipo TikTok
- **Intersection Observer** para autoplay de videos
- **Modal de creación** de posts con tags y visibilidad
- **Visualización de Time Capsules** con botón Tap Tap
- **Barra de progreso** de revelación de piezas
- **Indicadores de gamificación**: Fuego de racha, RP, inventario

---

## 🚀 Cómo Ejecutar

```bash
# Sincronizar dependencias
uv sync

# Ejecutar aplicación
uv run python3 app.py

# Ejecutar tests E2E
uv run python3 scripts/e2e_tests.py

# Health check
uv run python3 scripts/health_check.py
```

**Requisitos:**
- Python 3.12+
- MongoDB corriendo en localhost:27017
- Variables de entorno configuradas (ver app.py)

---

## 📊 Resumen de Implementación

| Nivel | Funcionalidad | Estado |
|-------|--------------|--------|
| 1️⃣ | Sistema de Relaciones | ✅ 100% |
| 1️⃣ | Gestión de Solicitudes | ✅ 100% |
| 1️⃣ | Visualización de Perfiles | ✅ 100% |
| 1️⃣ | Likes con Persistencia | ✅ 100% |
| 2️⃣ | Privacidad Militar | ✅ 100% |
| 2️⃣ | Feed "Para Ti" | ✅ 100% |
| 2️⃣ | Feed "Amigos" | ✅ 100% |
| 2️⃣ | Comentarios | ✅ 100% |
| 3️⃣ | Motor de Rachas | ✅ 100% |
| 3️⃣ | Sistema de Reputación | ✅ 100% |
| 3️⃣ | Economía Virtual | ✅ 100% |
| 4️⃣ | Time Capsule | ✅ 100% |
| 4️⃣ | Tap Tap | ✅ 100% |
| 4️⃣ | Tags Inteligentes | ✅ 100% |

**Total: 14/14 funcionalidades implementadas y funcionando** 🎉
