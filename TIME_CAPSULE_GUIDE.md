# ⏳ Guía de Uso: Time Capsule

## ¿Qué es Time Capsule?

Time Capsule es una característica única de EK que te permite crear **publicaciones bloqueadas** que se revelan en el futuro. Es como enterrar un tesoro que solo se puede abrir después de cierto tiempo o después de que la comunidad interactúe con él.

## 🎯 Dos Formas de Desbloqueo

### 1. **Desbloqueo por Fecha** ⏰
El post se desbloquea automáticamente cuando llega la fecha/hora establecida.

### 2. **Desbloqueo por Taps** 👆
Los usuarios pueden hacer clic en "Tap Tap!" para revelar gradualmente el contenido. Cada tap revela una pieza del video.

**Nota:** El post se desbloquea cuando se cumple **cualquiera** de las dos condiciones.

---

## 📝 Cómo Crear un Time Capsule (Interfaz Web)

### Pasos:

1. **Inicia sesión** en tu cuenta de EK
2. **Haz clic en el botón `+`** (parte inferior derecha del feed)
3. **Completa el formulario:**
   - Escribe tu mensaje
   - Agrega un video (URL de YouTube o sube archivo)
   - Selecciona tags
   - Elige visibilidad

4. **Activa Time Capsule:**
   - ✅ Marca la casilla **"⏳ Time Capsule (Publicación Bloqueada)"**
   - Aparecerá un panel con opciones adicionales:

5. **Configura el Time Capsule:**
   - **🗓️ Fecha de Desbloqueo:** Selecciona la fecha y hora cuando el post se desbloqueará automáticamente
   - **🧩 Piezas para Revelar:** Número de "taps" necesarios para desbloquear (10-500)
     - Menos piezas = Se desbloquea más rápido con taps
     - Más piezas = Requiere más interacción comunitaria

6. **Publicar:**
   - Haz clic en **"Publicar (+5 RP)"**
   - Verás un mensaje: "¡Time Capsule creado! ⏳"

---

## 🔧 Cómo Crear un Time Capsule (API)

### Endpoint:
```
POST /api/posts
```

### Headers:
```
Authorization: Bearer <tu_token>
Content-Type: application/json
```

### Body:
```json
{
  "content": "Este es mi mensaje secreto del futuro!",
  "video_url": "https://www.youtube.com/watch?v=dQw4w9WgXcQ",
  "tags": ["timecapsule", "sorpresa"],
  "visibility": "public",
  "unlock_at": "2026-01-26T12:00:00Z",  // ISO 8601 format
  "pieces": 100                          // Número de taps necesarios
}
```

### Ejemplo con cURL:
```bash
# 1. Login y obtener token
TOKEN=$(curl -s -X POST http://localhost:5000/login \
  -H "Content-Type: application/json" \
  -d '{"email": "tu@email.com", "password": "tu_password"}' \
  | python3 -c "import sys, json; print(json.load(sys.stdin)['token'])")

# 2. Calcular fecha futura (ejemplo: 1 hora desde ahora)
UNLOCK_DATE=$(python3 -c "from datetime import datetime, timedelta, timezone; print((datetime.now(timezone.utc) + timedelta(hours=1)).isoformat())")

# 3. Crear Time Capsule
curl -X POST http://localhost:5000/api/posts \
  -H "Content-Type: application/json" \
  -H "Authorization: Bearer $TOKEN" \
  -d "{
    \"content\": \"🎁 Mensaje del futuro!\",
    \"video_url\": \"https://www.youtube.com/watch?v=dQw4w9WgXcQ\",
    \"tags\": [\"timecapsule\"],
    \"visibility\": \"public\",
    \"unlock_at\": \"$UNLOCK_DATE\",
    \"pieces\": 100
  }"
```

---

## 🎮 Cómo Interactuar con un Time Capsule

### Para Espectadores:

1. **En el Feed:**
   - Los Time Capsules aparecen con un **candado 🔒**
   - El video está oculto/pixelado

2. **Ver Progreso:**
   - Barra de progreso muestra el % revelado
   - Texto indica cuánto falta

3. **Hacer Tap:**
   - Haz clic en el botón **"Tap Tap!"**
   - Cada clic revela un 2% del contenido (si hay 50 piezas)
   - La barra de progreso se actualiza en tiempo real

4. **Desbloqueo:**
   - Cuando el progreso llega al **100%** o cuando pasa la **fecha establecida**
   - El post se recarga automáticamente mostrando el video completo
   - El candado 🔒 desaparece

---

## 💡 Casos de Uso

### 🎉 **Anuncios Importantes**
Revela un anuncio especial en una fecha específica (lanzamiento de producto, evento, etc.)

### 🎁 **Retos Comunitarios**
"Este video se desbloqueará cuando la comunidad haga 1000 taps"

### ⏰ **Contenido Programado**
Publica contenido que se revelará automáticamente a una hora específica

### 🎊 **Sorpresas de Cumpleaños**
Crea un mensaje que se desbloqueará el día del cumpleaños de alguien

### 🏆 **Gamificación**
"Primer usuario en desbloquearlo gana un premio"

---

## 📊 Configuración Recomendada

### Para Revelación Rápida (< 1 hora):
```
unlock_at: 30 minutos - 1 hora desde ahora
pieces: 20-50
```

### Para Revelación Media (1 día):
```
unlock_at: 24 horas desde ahora
pieces: 100-200
```

### Para Revelación Lenta (1 semana):
```
unlock_at: 7 días desde ahora
pieces: 300-500
```

---

## 🔒 Privacidad de Time Capsules

- **Público:** Cualquiera puede hacer tap y ver el progreso
- **Solo Amigos:** Solo tus amigos pueden interactuar
- **Privado:** Solo tú puedes ver y hacer tap

**Nota:** Los taps de cada usuario se guardan individualmente, pero el progreso de desbloqueo es **global** (suma de todos los taps de todos los usuarios).

---

## ❓ Preguntas Frecuentes

### ¿Puedo editar un Time Capsule después de publicarlo?
No, una vez publicado no se puede editar. Esto mantiene la integridad de la "cápsula del tiempo".

### ¿Puedo ver mi propio Time Capsule antes de que se desbloquee?
No, incluso el creador debe esperar o hacer taps como todos los demás. ¡Es parte de la diversión!

### ¿Qué pasa si nadie hace taps?
Se desbloqueará automáticamente cuando llegue la fecha establecida.

### ¿Puedo hacer múltiples taps?
Sí, puedes seguir haciendo taps hasta que se desbloquee completamente.

### ¿Los taps consumen RP?
No, hacer taps es gratis. Es una forma de interacción comunitaria.

### ¿Qué formato de fecha debo usar?
ISO 8601: `YYYY-MM-DDTHH:MM:SSZ` (ejemplo: `2026-01-26T15:30:00Z`)

---

## 🎨 Personalización Futura

### Próximas Features (Roadmap):
- 🎨 Efectos de desbloqueo personalizados
- 🔔 Notificaciones cuando un Time Capsule se desbloquea
- 🏅 Badges para "primeros en desbloquear"
- 📊 Analytics: ¿quién hizo más taps?
- 🎁 Recompensas RP por participar en Time Capsules

---

## 🧪 Demo: Post de Prueba Creado

**ID del Post:** `69766619ee3cd2791da699f9`

**Detalles:**
- 📅 Se desbloquea en: **2 minutos** desde su creación
- 🧩 O después de **50 taps**
- 🎥 Video: YouTube (Rick Astley - Never Gonna Give You Up)
- 👤 Usuario: `capsule_tester`

**Para probarlo:**
1. Abre http://localhost:5000
2. Login: `capsule@ek.com` / `test123`
3. Busca el post con candado 🔒
4. Haz clic en "Tap Tap!" varias veces
5. Observa cómo sube la barra de progreso

---

**¡Diviértete creando tus propias cápsulas del tiempo!** ⏳✨
