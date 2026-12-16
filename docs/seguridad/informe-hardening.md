# Informe de seguridad 3.6 · SIGES-BO V3

Base `main` en `0fc12d7934ae`. Se revisaron el inventario Git, migraciones 001–013, esquema, autenticación, gestión, permisos, consultas, Dockerfiles, Compose, Caddy y documentación de despliegue. La gravedad estima el impacto de cada condición observada en código. No establece que haya ocurrido un incidente en AWS.

## Diagnóstico y tratamiento

| Prioridad | Condición observada | Cambio y límite |
|---|---|---|
| Alta | El pool aceptaba la identidad Oracle proporcionada por configuración, incluso una administrativa | `database/oracle.py` restringe la cuenta de ejecución. `settings.py` valida al iniciar producción. Verificar privilegios reales con 02 y 04 |
| Alta | La consulta directa de placa del operador admitía registros fuera del conjunto sintético aunque la búsqueda y el POS estaban restringidos | `main.vehicle` reutiliza `busqueda.vehicle_scope` y vincula también al titular en SQL. El POS mantiene acceso a vehículos sintéticos para una estación activa asignada, sin exigir una compra previa |
| Alta | El despliegue HTTPS heredaba valores locales de cookies y origen. Se aceptaban escrituras sin Origin | La superposición HTTPS exige dominio, origen único y cookies seguras. Los clientes de escritura deben enviar el Origin público exacto. Se rechaza además Sec-Fetch-Site cross-site |
| Alta | La validación estándar podía devolver los campos enviados, incluidas credenciales, y algunos errores transferían texto de Oracle | Respuesta 422 sin valores ni estructura interna, mensajes de negocio locales por código, 503 genérico y registro de plantilla de ruta. La imagen de API desactiva el registro de URLs de acceso |
| Alta | pip-audit señaló 14 avisos en Starlette 0.46.2, dependencia de FastAPI 0.115.12 | Se fijaron FastAPI 0.168.1 y Starlette 1.10.0. Repetición sin avisos reportados. No demuestra ausencia de fallos ni explotabilidad anterior |
| Media | El fragmento del enlace de recuperación persistía en la barra del navegador. Alta por consola y recuperación admitían espacios como longitud efectiva | Se retira el fragmento al montar el formulario. Alta, gestión y recuperación exigen al menos 12 caracteres tras quitar espacios exteriores y máximo 256 en total. No se transforma la clave almacenada |
| Media | Faltaban exclusiones para copias y credenciales en contextos de imagen y una política de contenido de la web | Exclusiones Git y Docker, CSP de la SPA con scripts propios, estilos en línea para la interfaz y teselas de OpenStreetMap. Comprobar cabeceras y mapa en Caddy |

## Límites de confianza

- SYS se reserva para administración interna y SYSTEM para tareas administrativas autorizadas. CARBURANTES posee objetos y ejecuta migraciones. CARBURANTES_API inicia sesión y cambia el esquema actual sin asumir la identidad del propietario. El aprovisionamiento por consola es independiente del pool. No aportar variables administrativas al servicio web.
- Los perfiles web PROPIETARIO, OPERADOR, ADMIN_ESTACION, SUPERVISOR, ADMIN_CENTRAL y AUDITOR viven en USUARIO_ROL y ROL. La sesión exige exactamente un rol admitido, cuenta activa y titular activo cuando corresponda. Se comprueba asignación vigente según hora boliviana y se usa el titular de sesión. Las rutas administrativas requieren rol específico.
- La lista de 04 deriva de las migraciones, incluido el reemplazo del INSERT general sobre estaciones por columnas. Solo se espera CREATE SESSION como privilegio de sistema y ningún rol nativo adicional. Verificar DBA, GRANT ANY PRIVILEGE, SELECT ANY TABLE, DROP ANY TABLE, otros ANY, delegación y PUBLIC, incluso fuera de la sesión activa. La lectura de USUARIO_SISTEMA y actualización de HASH_CREDENCIAL siguen siendo sensibles para inicio y recuperación. También se requieren DELETE en intentos y recuperación. No se revocaron permisos legítimos.
- Recepción, carga, precios, políticas y gestión utilizan procedimientos. Revisar en 03 los derechos del definidor y en código las comprobaciones de actor. AUTHID DEFINER no sustituye el control de acceso. La cuenta compartida confía en la identidad que aporta el servidor. Una filtración de esa cuenta requiere respuesta inmediata. No se cambió DDL ni se reservó una migración.
- Argon2id para claves nuevas, cinco intentos por cuenta y cuarenta por IP en ventanas de cinco minutos, sesión de ocho horas con HttpOnly, SameSite=Lax y Secure en HTTPS. Los valores aleatorios de sesión y recuperación se verifican mediante digest. Recuperación de un solo uso durante 15 minutos con revocación de sesiones. El indicador biométrico es simulado. No recopilar muestras reales ni divulgar correo, CI, placas o historial en evidencias.
- Los diagnósticos del catálogo no permiten concluir que todas las claves existentes sean fuertes. Revisar perfiles, inventario y rotación mediante [procedimiento manual](rotacion-credenciales.md). No realizar intentos de adivinación. La inspección de archivos versionados no cubre todo el historial, imágenes previas, logs externos o secretos de EC2.

## Riesgos abiertos

Priorizar publicación real de puertos, SG, cifrado y acceso a archivos, cuentas predeterminadas, privilegios efectivos y prueba de recuperación. Validar Caddy, proxy de IP real, SMTP y sesiones sobre Oracle antes de promover. Conservar la auditoría funcional. El cierre de auditoría nativa depende del PR aprobado de Lorena para 3.10. No se cambió el monitoreo de Oscar. Ver [matriz](matriz-hardening.md) y [evidencias](evidencias-3-6.md).

## Referencias y alcance

El [catálogo CIS Oracle Database](https://www.cisecurity.org/benchmark/oracle_database) orienta la selección del benchmark según versión. No se ejecutó una evaluación CIS ni se atribuyen identificadores o puntuaciones. Contrastar [Oracle Database Security Guide](https://docs.oracle.com/en/database/oracle/oracle-database/26/dbseg/index.html) y [Data Pump](https://docs.oracle.com/en/database/oracle/oracle-database/26/sutil/oracle-data-pump-overview.html) con la versión identificada por 01. [DBSAT](https://docs.oracle.com/en/database/oracle/security-assessment-tool/) queda sin ejecutar hasta confirmar compatibilidad, disponibilidad y condiciones de uso.

[ISO/IEC 27001:2022](https://www.iso.org/standard/27001) orienta la gestión del riesgo y [ISO/IEC 27002:2022](https://www.iso.org/standard/75652.html) la selección de controles. [NIST CSF 2.0](https://www.nist.gov/cyberframework) organiza identificación, protección, detección y recuperación. Estas correspondencias son orientativas y no implican certificación.
