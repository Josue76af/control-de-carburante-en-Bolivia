# API REST de SIGES-BO

La API versionada está bajo `/api/v1`. El contrato generado se sirve en `/api/openapi.json` y Swagger en `/api/docs`. El prefijo histórico `/api` sigue enrutable para el primer cliente. Las nuevas consultas paginadas responden con `items` y `total`.

| Operación | Rutas |
| --- | --- |
| Disponibilidad y entorno | `GET /health`, `GET /config` |
| Sesión | `POST /login`, `POST /logout`, `GET /me`, `POST /auth/recuperacion`, `POST /auth/restablecer` |
| Propietario | `GET /propietario/vehiculos`, `GET /propietario/cupo`, `GET /propietario/historial`, `GET /pos/comprobantes/{codigo}` y `/pdf` |
| Operación | `GET /mangueras`, `POST /pos/estimar`, `POST /pos/autorizar`, `POST /pos/{codigo}/confirmar`, `POST /pos/{codigo}/cancelar` |
| Administración nacional | `GET /administracion/catalogos`, `POST /administracion/politicas`, `POST /administracion/precios`, `GET /administracion/estaciones/{codigo}`, `POST /administracion/estaciones` y `POST /administracion/estaciones/{codigo}` |
| Estaciones e inventario | `GET /estaciones`, `GET /inventario`, `GET /inventario/opciones`, `POST /inventario/recepciones`, `POST /inventario/mediciones` |
| Fiscalía y reclamos | `GET /alertas`, `POST /alertas/{id}/estado`, `GET/POST /reclamos`, `POST /reclamos/{id}/estado`, `GET /auditoria` |
| Analítica | `GET /resumen`, `GET /reportes`, `GET /reportes/{tipo}`, `GET /reportes/{tipo}/exportar` |

`/estaciones`, `/inventario`, `/alertas`, `/reclamos` y `/auditoria` admiten `pagina`, `limite` y `buscar`. Los reportes usan `desde`, `hasta`, `pagina` y `limite`; el reporte de vehículos acepta `placa`. La exportación admite `csv`, `xlsx` y `pdf` hasta 5.000 filas por período, con reducción de intervalo cuando se supera el límite.

Los endpoints mutadores esperan el origen configurado. Una cookie HttpOnly autentica al usuario. El código de reserva es una cadena de 8 a 80 caracteres alfanuméricos o guiones. En el flujo Oracle de demostración, las evidencias son `HUELLA_SIMULADA`, `ALTERNATIVA_SIMULADA` y `NO_VERIFICADA`. Repetir la confirmación con el mismo código y los mismos litros devuelve el resultado persistido.

La confirmación del protocolo anterior `/cargas/confirmar` responde 503 en Oracle. En el POS Oracle la confirmación requiere el código reservado en `/pos`. Ante una caída de Oracle, la API devuelve 503 y el frontend muestra el mensaje de servicio.
