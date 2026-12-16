# SIGES-BO · Matriz de seguridad 3.6

Corte del 16 de diciembre de 2026. La columna de evidencia distingue pruebas locales de comprobaciones pendientes. Los números 01 a 05 corresponden a los [scripts SQL](../../database/seguridad/). Véanse el [informe](informe-hardening.md) y la [guía de evidencias](evidencias-3-6.md).

| Control de seguridad | Referencia normativa o técnica | Riesgo que pretende mitigar | Implementación realizada | Evidencia de cumplimiento | Resultado de la verificación |
|---|---|---|---|---|---|
| SEG-01 Gestión de usuarios | Oracle Security Guide, gestión de identidades | Cuentas inactivas o roles ambiguos | Cuenta técnica única y sesión con un solo rol web vigente | Prueba de sesión local. Pendiente inventario 01 y 02 | CUMPLE PARCIALMENTE |
| SEG-02 Roles y privilegios | CIS Oracle y guía Oracle, mínimo privilegio | Acceso global o delegado | Comparación de permisos por objeto y columna con migraciones y revisión de la jerarquía de roles | Lista estática 003–013. Faltan 02 y 04 reales | CUMPLE PARCIALMENTE |
| SEG-03 Autenticación y contraseñas | ISO/IEC 27002 y Oracle, autenticación | Suplantación y reutilización de sesión | Argon2id, límites, recuperación, cookies y guía de rotación | Pruebas locales de API y navegador. Faltan perfiles Oracle y TLS real | CUMPLE PARCIALMENTE |
| SEG-04 Separación administrativa | Oracle Security Guide, separación de funciones | Uso de una cuenta privilegiada desde la web | El pool solo admite CARBURANTES_API | Configuración negativa local. Faltan 02 y 04 | CUMPLE PARCIALMENTE |
| SEG-05 Restricción de objetos | Oracle, derechos del definidor y permisos | Acceso a otra persona o estación | Alcance compartido, parámetros enlazados y procedimientos específicos | Pruebas de acceso aisladas. Faltan AUTHID y ensayos 03–05 | CUMPLE PARCIALMENTE |
| SEG-06 Seguridad de red | NIST CSF 2.0, Proteger | Servicios privados accesibles por Internet | Proxy HTTPS, redes separadas y comprobador Linux | Compose revisado y Bash validado. Faltan sockets, Docker, SG y TLS en EC2 | PENDIENTE DE VERIFICACIÓN |
| SEG-07 Protección de datos | ISO/IEC 27002, protección de información | Filtrado de secretos y datos personales | Validación sin eco, errores locales, CSP, origen estricto y exclusiones | Pruebas HTTP locales. Faltan cabeceras desplegadas, permisos y cifrado | CUMPLE PARCIALMENTE |
| SEG-08 Auditoría | NIST CSF 2.0, Detectar | Operaciones sin trazabilidad | Revisión de auditoría funcional y consulta agregada | Código de autenticación y gestión. Faltan eventos reales y PR de Lorena | CUMPLE PARCIALMENTE |
| SEG-09 Respaldo y recuperación | Oracle Data Pump y NIST CSF 2.0, Recuperar | Pérdida de datos | Procedimiento de exportación y restauración aislada | [Guía](respaldo-recuperacion.md) sin ensayo ejecutado | PENDIENTE DE VERIFICACIÓN |
| SEG-10 Integridad | Oracle, restricciones y transacciones | Registros inválidos o parciales | Diagnóstico de objetos y ensayos con rollback | DDL revisado. Faltan 03 y 05 en Oracle | CUMPLE PARCIALMENTE |

Usar CUMPLE únicamente con evidencia completa. Una desviación confirmada sin corregir se registra como NO CUMPLE. Usar NO APLICA solo con justificación documentada. Ninguna fila acredita una certificación.
