# Social Network V11 - Red Social con Gamificación

Proyecto de red social estilo TikTok con funcionalidades avanzadas de gamificación, privacidad y Time Capsules.

## 📋 Descripción

Red social completa implementada con Flask, MongoDB y autenticación JWT. Incluye:
- 🔗 Sistema social completo (follow/friends/solicitudes)
- 🛡️ Privacidad avanzada por perfil y por post
- 🎮 Gamificación con rachas, reputación e inventario
- ⏳ Time Capsules con mecánica "Tap Tap"
- 🏷️ Sistema de recomendación basado en tags

## 🚀 Inicio Rápido

Este proyecto usa exclusivamente `uv` como gestor de paquetes/entorno. No se debe usar `pip` directamente.

### Requisitos Previos
- Python 3.12+
- MongoDB corriendo en `localhost:27017`
- Usuario: `root`, Password: `passwordV11`

### Comandos Básicos

```bash
# Sincronizar dependencias
uv sync

# Ejecutar la aplicación
uv run python3 app.py

# Ejecutar pruebas E2E
uv run python3 scripts/e2e_tests.py

# Ejecutar script de salud
uv run python3 scripts/health_check.py

# Demostración completa de funcionalidades
uv run python3 scripts/demo_completa.py
```

## 📚 Documentación

### Funcionalidades Completas
Ver [FEATURES.md](FEATURES.md) para documentación detallada de:
- Nivel 1: Núcleo Social
- Nivel 2: Privacidad y Lógica
- Nivel 3: Gamificación
- Nivel 4: Time Capsules e Innovación

### Endpoints API

#### Autenticación
- `POST /register` - Crear cuenta
- `POST /login` - Iniciar sesión (devuelve JWT)

#### Posts
- `POST /api/posts` - Crear post
- `GET /api/posts` - Feed público/personalizado
- `GET /api/feed/for-you` - Feed personalizado con scoring
- `GET /api/feed/friends` - Feed exclusivo de amigos
- `PUT /api/posts/<id>` - Editar post
- `DELETE /api/posts/<id>` - Eliminar post

#### Interacciones
- `POST /api/posts/<id>/like` - Dar like
- `DELETE /api/posts/<id>/like` - Quitar like
- `POST /api/posts/<id>/comments` - Agregar comentario
- `GET /api/posts/<id>/comments` - Listar comentarios
- `POST /api/posts/<id>/tap` - Revelar piezas de Time Capsule
- `POST /api/posts/<id>/view` - Trackear visualización

#### Social
- `POST /api/follow` - Seguir usuario
- `DELETE /api/follow` - Dejar de seguir
- `POST /api/friends/request` - Enviar solicitud de amistad
- `POST /api/friends/accept` - Aceptar solicitud
- `POST /api/friends/reject` - Rechazar solicitud

#### Perfiles
- `GET /api/profile/<username>` - Ver perfil
- `GET /api/profile/<username>/posts` - Posts del usuario
- `GET /api/profile/<username>/followers` - Lista de seguidores

#### Gamificación
- `POST /api/streak/use-lifesaver` - Usar item lifesaver

#### Utilidades
- `GET /health` - Health check con latencia de BD

## 🎮 Características Destacadas

### Sistema de Gamificación
- **Reputación**: Gana puntos por actividad (posts, likes, login diario)
- **Rachas**: Login diario incrementa racha con colores (🟠→🔵→🟣)
- **Inventario**: Cofres cada 7 días, Lifesavers para proteger rachas

### Time Capsules
Posts que se desbloquean en el futuro con mecánica interactiva:
```json
{
  "video_url": "...",
  "unlock_at": "2026-12-31T23:59:59Z",
  "pieces": 100
}
```
Los usuarios pueden hacer "Tap Tap" para revelar piezas gradualmente.

### Privacidad Avanzada
- Perfiles privados requieren solicitud de amistad
- Visibilidad por post: `public`, `friends`, `private`
- Seguidores anónimos hasta que se convierten en amigos

### Sistema de Recomendación
- Tracking automático de tags consumidos
- Feed personalizado basado en intereses
- Boost de contenido reciente y popular

## 🧪 Testing

### Suite E2E Completa
```bash
uv run python3 scripts/e2e_tests.py
```

Verifica:
- ✅ Registro y autenticación
- ✅ Creación de posts
- ✅ Sistema de likes (con prevención de duplicados)
- ✅ Comentarios
- ✅ Privacidad (perfiles privados)
- ✅ Solicitudes de amistad
- ✅ Time Capsules y Tap Tap
- ✅ Health check

### Demostración Interactiva
```bash
uv run python3 scripts/demo_completa.py
```

Crea usuarios de prueba y demuestra todas las funcionalidades.

## 📊 Base de Datos

### Schema V2: Gamification Ready

**Colección `users`:**
```javascript
{
  username, email, password,
  role, created_at, is_private,
  followers: [], following: [], friends: [], friend_requests: [],
  reputation,
  streak: {days, last_active, frozen},
  inventory: {chests, skins, lifesavers},
  tags_interest: {}
}
```

**Colección `posts`:**
```javascript
{
  user_id, author, content, video_url,
  tags: [], visibility,
  likes, liked_by: [],
  unlock_at, pieces, tap_reveals: {},
  created_at
}
```

**Colección `comments`:**
```javascript
{
  post_id, user_id, username, text, created_at
}
```

### Índices Optimizados
- `users.email` (unique)
- `users.username` (unique)
- `posts.created_at` (descending)
- `posts.visibility`

## 🌐 Frontend

### Páginas
- `/` - Feed principal (scroll estilo TikTok)
- `/login-page` - Login
- `/register-page` - Registro
- `/profile` - Perfil personal con gamificación

### Características UI
- Scroll snap para experiencia tipo TikTok
- Autoplay de videos con Intersection Observer
- Modal de creación de posts
- Visualización de Time Capsules con Tap Tap
- Indicadores de gamificación en tiempo real

## ⚙️ Configuración

### Variables de Entorno
```bash
SECRET_KEY=tu-clave-secreta
MONGO_URI=mongodb://root:passwordV11@localhost:27017/social_network?authSource=admin
MAX_LIKED_BY=10000
STREAK_DAILY_REP=3
REP_RECEIVE_LIKE=2
REP_POST_CREATE=5
CHEST_EVERY_DAYS=7
```

## 📈 Escalabilidad

Ver [docs/tap_reveals.md](docs/tap_reveals.md) para consideraciones de escalabilidad sobre:
- Migración de `tap_reveals` a colección separada
- Límites en arrays de `liked_by`
- Estrategias de paginación

## 🛠️ Stack Tecnológico

- **Backend**: Flask (Python 3.12+)
- **Base de Datos**: MongoDB
- **Autenticación**: JWT + Bcrypt
- **Validación**: Pydantic v2
- **Gestor de Paquetes**: uv

## 📝 Notas

- El `uv.lock` contiene un lock de paquetes
- Evita ejecutar `pip install` o `pip3 install`; usa `uv` para reproducibilidad
- MongoDB debe estar corriendo antes de iniciar la aplicación
- Los tests E2E crean datos de prueba en la BD

## ✅ Estado del Proyecto

**14/14 Funcionalidades Implementadas** 🎉

- ✅ Nivel 1: El Núcleo Social (5/5)
- ✅ Nivel 2: Privacidad y Lógica (4/4)
- ✅ Nivel 3: Gamificación (3/3)
- ✅ Nivel 4: Innovación (2/2)

Todas las funcionalidades están probadas y funcionando correctamente.