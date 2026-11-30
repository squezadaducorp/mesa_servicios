/* =====================================================================
   Regímenes Especiales: 15 subcategorías ampliadas (noviembre 2026).
   Idempotente (db-init lo ejecuta en cada arranque), pero aplica UNA sola vez (marca
   catalogo.regimenes_esp_2026_11): si después se editan en Administración › Categorías, no se vuelven a pisar.
   - Si la subcategoría ya existe (mismo nombre sin importar mayúsculas ni tildes) se ACTUALIZA: nombre,
     palabras clave y plantilla de respuesta sugerida; se reactiva si estaba inactiva o eliminada.
   - Si no existe se CREA.
   - Nombres antiguos equivalentes se renombran (no se duplican) y sus tickets conservan la subcategoría:
       «Admisión Temporal» -> «Admisión temporal con reexportación en el mismo estado»
       «Zona Franca»       -> «Zede / zona franca»
   - No borra ni desactiva otras subcategorías (p. ej. «Drawback» se mantiene).
   ===================================================================== */
SET NOCOUNT ON;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.configuracion WHERE clave = 'catalogo.regimenes_esp_2026_11')
   AND EXISTS (SELECT 1 FROM dbo.categorias WHERE codigo = 'REGIMENES_ESP')
BEGIN
    DECLARE @cat INT = (SELECT id FROM dbo.categorias WHERE codigo = 'REGIMENES_ESP');

    DECLARE @s TABLE (orden INT, nombre NVARCHAR(120), palabras NVARCHAR(1000), plantilla NVARCHAR(2000));
    INSERT INTO @s (orden, nombre, palabras, plantilla) VALUES
        ( 1, N'Admisión temporal para perfeccionamiento activo',
             N'ATPA,perfeccionamiento activo,admisión temporal,insumos,maquila',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Admisión temporal para perfeccionamiento activo". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, garantía vigente, cuadro insumo-producto y DAI cuando aplique). Le mantendremos informado/a.'),
        ( 2, N'Admisión temporal con reexportación en el mismo estado',
             N'admisión temporal,reexportación,mismo estado,equipos,maquinaria',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Admisión temporal con reexportación en el mismo estado". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, garantía vigente, plazo de permanencia y DAI cuando aplique). Le mantendremos informado/a.'),
        ( 3, N'Exportación temporal para perfeccionamiento pasivo',
             N'perfeccionamiento pasivo,exportación temporal,reparación,transformación en el exterior',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Exportación temporal para perfeccionamiento pasivo". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, detalle del proceso en el exterior y DAE cuando aplique). Le mantendremos informado/a.'),
        ( 4, N'Exportación temporal con reimportación en el mismo estado',
             N'exportación temporal,reimportación,mismo estado,exhibición,muestras',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Exportación temporal con reimportación en el mismo estado". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial o proforma, documento de transporte, fecha prevista de retorno y DAE cuando aplique). Le mantendremos informado/a.'),
        ( 5, N'Depósito aduanero',
             N'depósito aduanero,almacenamiento,bodega autorizada,suspensión de tributos',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Depósito aduanero". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, depósito de destino y DAI cuando aplique). Le mantendremos informado/a.'),
        ( 6, N'Transformación bajo control aduanero',
             N'transformación,control aduanero,procesamiento,producto resultante',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Transformación bajo control aduanero". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, descripción del proceso, producto resultante y DAI cuando aplique). Le mantendremos informado/a.'),
        ( 7, N'Zede / zona franca',
             N'ZEDE,zona franca,zona especial,ingreso,salida',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Zede / zona franca". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, autorización del operador de la zona y DAI/DAE cuando aplique). Le mantendremos informado/a.'),
        ( 8, N'Almacén libre',
             N'almacén libre,duty free,tienda libre,venta exenta',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Almacén libre". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, autorización del almacén y DAI cuando aplique). Le mantendremos informado/a.'),
        ( 9, N'Almacén especial',
             N'almacén especial,aprovisionamiento,naves,aeronaves,repuestos',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Almacén especial". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (factura comercial, documento de transporte, nave o aeronave de destino y DAI cuando aplique). Le mantendremos informado/a.'),
        (10, N'Devolución de mercancías / reimportación en el mismo estado',
             N'devolución,reimportación,mismo estado,retorno,rechazo',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Devolución de mercancías / reimportación en el mismo estado". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (DAE original, documento de transporte de retorno, motivo de la devolución y nota de crédito o carta del cliente). Le mantendremos informado/a.'),
        (11, N'Garantías específicas',
             N'garantía específica,póliza,renovación,ejecución,régimen especial',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Garantías específicas". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (trámite asociado, número de póliza, monto y fecha de vencimiento). Le mantendremos informado/a.'),
        (12, N'Pago garantizado',
             N'pago garantizado,tributos,garantía,levante',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Pago garantizado". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (DAI, liquidación de tributos y garantía o documento que respalda el pago). Le mantendremos informado/a.'),
        (13, N'Garantías generales',
             N'garantía general,póliza general,renovación,cupo,OCE',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Garantías generales". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (número de póliza, fecha de vencimiento y acción requerida: renovar, ampliar o consultar cupo). Le mantendremos informado/a.'),
        (14, N'Ferias internacionales',
             N'ferias,exhibición,muestras,evento internacional,admisión temporal',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Ferias internacionales". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (invitación o registro de la feria, fechas del evento, listado de mercancías y documento de transporte). Le mantendremos informado/a.'),
        (15, N'Traslados / tránsitos',
             N'traslado,tránsito aduanero,movilización,distrito,precinto',
             N'Estimado/a {solicitante}: hemos recibido su solicitud {numero} sobre "Traslados / tránsitos". {responsable} del equipo de Regímenes Especiales la está revisando. Para avanzar, por favor confirme o adjunte la documentación de soporte (documento de transporte, origen y destino, número de precinto y DAI/DAE cuando aplique). Le mantendremos informado/a.');

    /* Renombrar nombres antiguos equivalentes, solo si el nombre nuevo aún no existe */
    DECLARE @alias TABLE (viejo NVARCHAR(120), nuevo NVARCHAR(120));
    INSERT INTO @alias VALUES
        (N'Admisión Temporal', N'Admisión temporal con reexportación en el mismo estado'),
        (N'Zona Franca',       N'Zede / zona franca');

    UPDATE x SET x.nombre = a.nuevo
    FROM dbo.subcategorias x
    JOIN @alias a ON x.nombre COLLATE Latin1_General_CI_AI = a.viejo COLLATE Latin1_General_CI_AI
    WHERE x.categoria_id = @cat
      AND NOT EXISTS (SELECT 1 FROM dbo.subcategorias y
                      WHERE y.categoria_id = @cat
                        AND LTRIM(RTRIM(y.nombre)) COLLATE Latin1_General_CI_AI = a.nuevo COLLATE Latin1_General_CI_AI);

    /* Actualizar las que ya existen */
    UPDATE x SET x.nombre = s.nombre, x.palabras_clave = s.palabras, x.respuesta_plantilla = s.plantilla,
                 x.activo = 1, x.eliminado = 0
    FROM dbo.subcategorias x
    JOIN @s s ON LTRIM(RTRIM(x.nombre)) COLLATE Latin1_General_CI_AI = s.nombre COLLATE Latin1_General_CI_AI
    WHERE x.categoria_id = @cat;
    PRINT CONCAT(N'Regímenes Especiales: ', @@ROWCOUNT, N' subcategorías actualizadas');

    /* Crear las que faltan */
    INSERT INTO dbo.subcategorias (categoria_id, nombre, palabras_clave, respuesta_plantilla)
    SELECT @cat, s.nombre, s.palabras, s.plantilla
    FROM @s s
    WHERE NOT EXISTS (SELECT 1 FROM dbo.subcategorias x
                      WHERE x.categoria_id = @cat
                        AND LTRIM(RTRIM(x.nombre)) COLLATE Latin1_General_CI_AI = s.nombre COLLATE Latin1_General_CI_AI)
    ORDER BY s.orden;
    PRINT CONCAT(N'Regímenes Especiales: ', @@ROWCOUNT, N' subcategorías nuevas');

    INSERT INTO dbo.configuracion (clave, valor, descripcion)
    VALUES ('catalogo.regimenes_esp_2026_11', CONVERT(NVARCHAR(30), SYSUTCDATETIME(), 126),
            N'Fecha en que se cargaron las 15 subcategorías ampliadas de Regímenes Especiales (no editar)');
END
GO
