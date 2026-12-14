# Estado verificado de SIGES-BO

## Entregado en el repositorio

- Portada pública, mapa de demostración, navegación, modo claro y oscuro, punto de abastecimiento y paneles de los seis perfiles.
- API versionada, sesiones revocables, Argon2, recuperación por SMTP, validación territorial y respuesta de servicio interrumpido.
- Flujo POS Oracle académico con reserva, despacho parcial, reintento idempotente, comprobante PDF, alertas y trazabilidad.
- Administración central de estaciones, políticas y precios. Recepciones, medición de inventario, reclamos y resolución de alertas.
- Reportes paginados, CSV, XLSX y PDF. Semillas Oracle de demostración y configuración de Docker Compose con HTTPS.

## Límites verificados

- El puerto del túnel Oracle `127.0.0.1:11521` no respondió. Las credenciales Oracle están pendientes de configurar en el archivo local. No se aplicaron migraciones ni semillas a una instalación Oracle.
- La integración y las pruebas concurrentes con Oracle quedan pendientes. El simulador integrado se limita a personas y estaciones de demostración.
- El entorno de trabajo carece de un motor Docker. Se validaron los archivos Compose y Caddy. Las imágenes, el despliegue AWS y una URL HTTPS pública quedan pendientes.
- Vehículos y personas todavía carecen de gestión completa de documentos extranjeros y transferencias. También faltan el alta y aprobación de usuarios en la interfaz, turnos, proveedores y órdenes de suministro, el esquema visual y la administración completa de equipos, ajustes, anulaciones y conciliación.
- La PWA conserva la pantalla pública de interrupción. Las cargas internacionales offline, autorización de dispositivos, reservas offline y sincronización persistente siguen pendientes.
- El motor de riesgo carece de integración de rutas, perfil esperado frente al observado y observaciones independientes de auditoría. Los pagos y biometría son simulados; RUAT y lectores físicos requieren adaptadores autorizados.

Para los resultados ejecutados y pendientes, consulte [pruebas.md](pruebas.md).
