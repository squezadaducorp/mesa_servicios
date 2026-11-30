/* =====================================================================
   Regímenes Especiales: dejar SOLO las 15 subcategorías ampliadas (pedido 2026-11-30).
   Idempotente (db-init lo ejecuta en cada arranque), pero aplica UNA sola vez (marca
   catalogo.regimenes_esp_solo_15): si después se crea otra subcategoría en Administración, no se toca.
   - Las demás subcategorías de Regímenes Especiales (p. ej. «Drawback», «Admisión Temporal» si quedó
     duplicada, u otras creadas a mano) se eliminan con borrado lógico (eliminado = 1, activo = 0),
     igual que el botón Eliminar de Administración: dejan de aparecer al crear tickets, pero los tickets
     antiguos conservan su subcategoría en el historial.
   - No toca subcategorías de otras categorías.
   ===================================================================== */
SET NOCOUNT ON;
GO

IF NOT EXISTS (SELECT 1 FROM dbo.configuracion WHERE clave = 'catalogo.regimenes_esp_solo_15')
   AND EXISTS (SELECT 1 FROM dbo.categorias WHERE codigo = 'REGIMENES_ESP')
BEGIN
    DECLARE @cat INT = (SELECT id FROM dbo.categorias WHERE codigo = 'REGIMENES_ESP');

    DECLARE @quedan TABLE (nombre NVARCHAR(120));
    INSERT INTO @quedan (nombre) VALUES
        (N'Admisión temporal para perfeccionamiento activo'),
        (N'Admisión temporal con reexportación en el mismo estado'),
        (N'Exportación temporal para perfeccionamiento pasivo'),
        (N'Exportación temporal con reimportación en el mismo estado'),
        (N'Depósito aduanero'),
        (N'Transformación bajo control aduanero'),
        (N'Zede / zona franca'),
        (N'Almacén libre'),
        (N'Almacén especial'),
        (N'Devolución de mercancías / reimportación en el mismo estado'),
        (N'Garantías específicas'),
        (N'Pago garantizado'),
        (N'Garantías generales'),
        (N'Ferias internacionales'),
        (N'Traslados / tránsitos');

    UPDATE x SET x.eliminado = 1, x.activo = 0
    FROM dbo.subcategorias x
    WHERE x.categoria_id = @cat
      AND x.eliminado = 0
      AND NOT EXISTS (SELECT 1 FROM @quedan q
                      WHERE LTRIM(RTRIM(x.nombre)) COLLATE Latin1_General_CI_AI = q.nombre COLLATE Latin1_General_CI_AI);
    PRINT CONCAT(N'Regímenes Especiales: ', @@ROWCOUNT, N' subcategorías fuera de la lista eliminadas');

    INSERT INTO dbo.configuracion (clave, valor, descripcion)
    VALUES ('catalogo.regimenes_esp_solo_15', CONVERT(NVARCHAR(30), SYSUTCDATETIME(), 126),
            N'Fecha en que Regímenes Especiales quedó solo con las 15 subcategorías ampliadas (no editar)');
END
GO
