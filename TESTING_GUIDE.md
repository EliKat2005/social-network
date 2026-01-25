# 🧪 Guía de Testing - Red Social EK

## Checklist de Funcionalidades

### ✅ Nivel 1: Fundamentos Sociales

#### 1.1 Sistema de Relaciones
- [ ] **Seguir Usuario Público**
  1. Navegar a `/profile/<username>` de un usuario público
  2. Clic en "Seguir"
  3. Verificar que el botón cambie a "Dejar de Seguir"
  4. Verificar contador de seguidores +1

- [ ] **Dejar de Seguir**
  1. Estando siguiendo a alguien
  2. Clic en "Dejar de Seguir"
  3. Verificar que vuelva a "Seguir"
  4. Verificar contador de seguidores -1

- [ ] **Solicitud de Amistad (Usuario Privado)**
  1. Navegar a perfil privado
  2. Clic en "Solicitar Amistad"
  3. Verificar alerta "Solicitud enviada ✅"
  4. Botón debe cambiar a "Solicitud Enviada" (disabled)

- [ ] **Aceptar Solicitud de Amistad**
  1. Recibir solicitud de amistad
  2. Ir a "Mi Perfil" → "📬 Solicitudes"
  3. Ver solicitud pendiente
  4. Clic en "Aceptar"
  5. Verificar que aparezca en lista de amigos
  6. Verificar contador de amigos +1

- [ ] **Rechazar Solicitud**
  1. Recibir solicitud
  2. Ir a "📬 Solicitudes"
  3. Clic en "Rechazar"
  4. Verificar que desaparezca de la lista

#### 1.2 Visualización de Perfiles Ajenos
- [ ] **Navegar a Perfil Ajeno**
  1. En el feed, clic en `@username` de un post
  2. Verificar redirección a `/profile/<username>`
  3. Verificar estadísticas: Posts, Seguidores, Amigos, RP

- [ ] **Grilla de Videos**
  1. Abrir perfil de otro usuario
  2. Verificar que se muestren sus posts en grilla 3x3
  3. Clic en un video → debe redirigir al feed con ese post

- [ ] **Perfil Privado Sin Acceso**
  1. Abrir perfil privado sin ser amigo
  2. Verificar mensaje: "Este perfil es privado..."
  3. Verificar que no se muestren videos

#### 1.3 Sistema de Likes
- [ ] **Dar Like**
  1. En el feed, clic en ❤️ de un post
  2. Verificar que se ponga rojo (clase `liked`)
  3. Verificar contador +1
  4. Recargar página → Like debe persistir

- [ ] **Quitar Like**
  1. En un post con like
  2. Clic en ❤️ nuevamente
  3. Verificar que se deseleccione
  4. Verificar contador -1

- [ ] **Prevención de Duplicados**
  1. Dar like a un post
  2. Intentar dar like nuevamente (via API)
  3. Verificar que no incremente el contador

---

### ✅ Nivel 2: Privacidad y Lógica de Negocio

#### 2.1 Lógica de Privacidad
- [ ] **Perfil Privado: Solicitud en Lugar de Seguir**
  1. Abrir perfil con `is_private: true`
  2. Verificar botón "Solicitar Amistad" (no "Seguir")

- [ ] **Seguidor Anónimo**
  1. Usuario A: Perfil privado
  2. Usuario B: Perfil público
  3. A sigue a B
  4. B ve su lista de seguidores
  5. Verificar que A aparezca como "Anónimo" (hasta que sean amigos)

- [ ] **Contenido Oculto en Perfil Privado**
  1. Abrir perfil privado sin ser amigo
  2. Verificar posts ocultos
  3. Enviar solicitud de amistad
  4. Aceptar solicitud
  5. Verificar que ahora se vean los posts

#### 2.2 Feeds
- [ ] **Feed "Para Ti"**
  1. Ir a feed principal
  2. Verificar tab "Para Ti" activo
  3. Verificar mezcla de contenido:
     - Posts públicos populares
     - Posts de usuarios que sigues
     - Posts de amigos
  4. Dar like a varios posts de un tag específico (ej: #humor)
  5. Recargar feed → Verificar más posts de #humor

- [ ] **Feed "Amigos"**
  1. Clic en tab "Amigos"
  2. Verificar solo posts de amigos
  3. Verificar orden cronológico (más recientes primero)
  4. Si no hay amigos → Feed vacío

#### 2.3 Comentarios
- [ ] **Crear Comentario**
  1. Abrir modal de comentarios de un post
  2. Escribir texto y enviar
  3. Verificar que aparezca en la lista
  4. Verificar autor y timestamp

- [ ] **Ver Comentarios**
  1. Clic en 💬 de un post
  2. Verificar lista de comentarios ordenada cronológicamente

---

### ✅ Nivel 3: Gamificación y Retención

#### 3.1 Motor de Rachas
- [ ] **Racha Inicial**
  1. Crear cuenta nueva
  2. Login → Verificar racha = 1 día
  3. Verificar +3 RP ganado

- [ ] **Racha Consecutiva**
  1. Día 1: Login (racha = 1)
  2. Día 2: Login (racha = 2)
  3. Día 3: Login (racha = 3)
  4. Verificar +3 RP por cada día

- [ ] **Cambio de Color de Fuego**
  1. Racha 1-7 días → 🔥 Naranja
  2. Racha 8-30 días → 🔥 Azul
  3. Racha 31+ días → 🔥 Violeta

- [ ] **Romper Racha**
  1. Tener racha activa
  2. No hacer login por 2+ días
  3. Login nuevamente
  4. Verificar racha = 1 (reiniciada)

#### 3.2 Sistema de Reputación
- [ ] **Ganar RP por Post**
  1. Crear post
  2. Verificar +5 RP

- [ ] **Ganar RP por Like Recibido**
  1. Otro usuario da like a tu post
  2. Verificar +2 RP

- [ ] **Ganar RP por Racha**
  1. Login diario
  2. Verificar +3 RP

- [ ] **Perder RP por Eliminar Post**
  1. Eliminar un post
  2. Verificar -5 RP
  3. Verificar que RP no baje de 0

#### 3.3 Economía Virtual
- [ ] **Cofre por 7 Días de Racha**
  1. Completar 7 días consecutivos
  2. Login día 7
  3. Verificar +1 cofre en inventario

- [ ] **Usar Lifesaver**
  1. Tener lifesaver en inventario
  2. Ir a perfil → "🛡️ Usar Lifesaver"
  3. Verificar racha congelada (`frozen: true`)
  4. No hacer login por 1 día
  5. Login siguiente día
  6. Verificar racha NO se perdió
  7. Verificar `frozen: false`

---

### ✅ Nivel 4: Innovación "Killer Features"

#### 4.1 Time Capsule
- [ ] **Crear Post Bloqueado**
  1. Al crear post, marcar como "Time Capsule"
  2. Establecer `unlock_at` (ej: fecha futura)
  3. Establecer `pieces` (ej: 100)
  4. Publicar
  5. Verificar que aparezca con 🔒 en el feed

- [ ] **Mecánica Tap Tap**
  1. Abrir post bloqueado
  2. Clic en "Tap Tap"
  3. Verificar barra de progreso +1%
  4. Hacer 50 taps
  5. Verificar 50% revelado
  6. Hacer 50 taps más
  7. Verificar 100% revelado → Video desbloqueado

- [ ] **Desbloqueo Automático por Fecha**
  1. Crear post con `unlock_at` en 5 minutos
  2. Esperar 5 minutos
  3. Recargar feed
  4. Verificar post desbloqueado automáticamente

#### 4.2 Tags Inteligentes
- [ ] **Aprendizaje de Preferencias**
  1. Ver varios posts con tag #humor
  2. Verificar en DB: `user.tags_interest["#humor"]` incrementa
  3. Ver posts con tag #tech
  4. Verificar `user.tags_interest["#tech"]` incrementa

- [ ] **Recomendación Personalizada**
  1. Consumir muchos posts de #gaming (ej: 10 posts)
  2. Consumir pocos posts de #music (ej: 2 posts)
  3. Ir a feed "Para Ti"
  4. Verificar más posts de #gaming que #music
  5. Posts de #gaming deben aparecer primero (mayor score)

---

## 🔧 Testing Manual via Postman/cURL

### Autenticación
```bash
# Registro
curl -X POST http://localhost:5000/api/register \
  -H "Content-Type: application/json" \
  -d '{
    "username": "testuser",
    "email": "test@example.com",
    "password": "password123"
  }'

# Login
curl -X POST http://localhost:5000/api/login \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "password123"
  }'
# Guardar el token retornado
```

### Relaciones Sociales
```bash
# Seguir usuario
curl -X POST http://localhost:5000/api/social/follow \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"target_username": "otrousuario"}'

# Enviar solicitud de amistad
curl -X POST http://localhost:5000/api/social/friends/request \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"target_username": "otrousuario"}'

# Ver perfil
curl -X GET http://localhost:5000/api/social/profile/otrousuario \
  -H "Authorization: Bearer <TOKEN>"
```

### Posts
```bash
# Crear post
curl -X POST http://localhost:5000/api/posts \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Mi primer post!",
    "video_url": "https://youtube.com/watch?v=...",
    "tags": ["#humor", "#tech"],
    "visibility": "public"
  }'

# Like
curl -X POST http://localhost:5000/api/posts/<POST_ID>/like \
  -H "Authorization: Bearer <TOKEN>"

# Comentar
curl -X POST http://localhost:5000/api/posts/<POST_ID>/comments \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"text": "Genial!"}'
```

### Feeds
```bash
# Feed Para Ti
curl -X GET http://localhost:5000/api/feed/for-you \
  -H "Authorization: Bearer <TOKEN>"

# Feed Amigos
curl -X GET http://localhost:5000/api/feed/friends \
  -H "Authorization: Bearer <TOKEN>"
```

### Gamificación
```bash
# Usar lifesaver
curl -X POST http://localhost:5000/api/gamification/streak/use-lifesaver \
  -H "Authorization: Bearer <TOKEN>"
```

### Time Capsule
```bash
# Crear post bloqueado
curl -X POST http://localhost:5000/api/posts \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{
    "content": "Post del futuro!",
    "video_url": "...",
    "tags": ["#timecapsule"],
    "visibility": "public",
    "unlock_at": "2026-01-26T12:00:00Z",
    "pieces": 100
  }'

# Tap tap
curl -X POST http://localhost:5000/api/posts/<POST_ID>/tap \
  -H "Authorization: Bearer <TOKEN>"
```

---

## 🐛 Tests de Regresión

### Casos Edge
- [ ] Usuario intenta seguirse a sí mismo → Error
- [ ] Like a post inexistente → Error 404
- [ ] Comentario vacío → Error 400
- [ ] Solicitud de amistad a sí mismo → Error
- [ ] Usar lifesaver sin tener → Error
- [ ] Tap en post no bloqueado → No efecto
- [ ] Feed sin autenticación → Solo posts públicos

### Performance
- [ ] Feed con 1000+ posts carga en <2s
- [ ] Scroll infinito funciona sin lag
- [ ] Compresión de video reduce 40-75% de tamaño
- [ ] Like/Unlike respuesta instantánea

---

## ✅ Checklist de Despliegue

### Pre-Despliegue
- [ ] MongoDB corriendo
- [ ] Variables de entorno configuradas
- [ ] `.venv` activado
- [ ] Dependencias instaladas (`pip install -r requirements.txt`)

### Post-Despliegue
- [ ] Servidor inicia sin errores
- [ ] Puede crear cuenta
- [ ] Puede hacer login
- [ ] Puede crear post
- [ ] Feed carga correctamente

---

**Última actualización:** 25 de enero de 2026
