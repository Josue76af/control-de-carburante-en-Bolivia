# SIGES-BO

**Sistema de Gestión de Estaciones de Servicio – Bolivia**

Gestión inteligente. Control transparente.

Proyecto académico de **DEVAST × Universidad Mayor de San Simón**. SIGES-BO es independiente de las instituciones gubernamentales.

## Ejecutar el proyecto

- [Instalación local y conexión Oracle](docs/ejecucion_local.md)
- [Guía de demostración](docs/demostracion.md)
- [Preparación de EC2 y HTTPS](docs/despliegue-aws.md)
- [Estado de implementación y resultados](docs/web_estado.md)

La demostración inmediata funciona en `http://127.0.0.1:5173` con datos sintéticos regenerados al reiniciar el servidor. El modo Oracle usa `FREEPDB1`, el esquema `CARBURANTES` y la cuenta `CARBURANTES_API`.

## Diseño y reglas

- [Auditoría técnica inicial](docs/auditoria-tecnica.md)
- [Arquitectura y decisiones de datos](docs/arquitectura.md)
- [Modelo entidad-relación con las migraciones](docs/ER_siges_bo.mmd)
- [Matriz de permisos](docs/permisos.md)
- [Contratos y procedimientos de la API](docs/api.md)
- [Matriz de reglas de negocio](docs/trazabilidad.md)
- [Casos de prueba y evidencia](docs/pruebas.md)

`frontend` contiene React, TypeScript y Vite. `backend` contiene la API FastAPI modular y la demostración local. `database` conserva los cuatro módulos históricos, las migraciones de aplicación y las semillas Oracle. `deploy` contiene la configuración de HTTPS para AWS.

## SIGES-BO V2

La [guía por perfil](docs/paneles-v2.md) reúne los recorridos del POS, la supervisión y la fiscalización. Consulte los [nueve indicadores](docs/indicadores-v2.md), el [diccionario de datos](docs/diccionario-v2.md), el [procedimiento de migración y recuperación](docs/migracion-v2.md) y las [pruebas de la V2](docs/pruebas-v2.md).
