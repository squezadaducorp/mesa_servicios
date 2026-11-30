/* =====================================================================
   Horarios por sucursal y turno de almuerzo (SLA).
   Idempotente (db-init lo ejecuta en cada arranque).
   - Cada persona tiene sucursal (Guayaquil, Quito, Tababela) y jornada (horario con su almuerzo).
   - El SLA de cada ticket corre con la jornada de quien lo atiende; mientras no tiene responsable, con la del solicitante.
     Sin jornada asignada se usa el horario predeterminado (como hasta ahora).
   - Los feriados pueden ser de todas las sucursales o solo de una.
   - Las jornadas iniciales se crean UNA sola vez (marca horarios.sucursales_aplicado); luego se editan en
     Administración › SLA › Horarios por sucursal.
   - No modifica tickets existentes ni el horario predeterminado.
   ===================================================================== */
SET NOCOUNT ON;
GO

IF COL_LENGTH('dbo.horarios_laborales', 'sucursal') IS NULL
    ALTER TABLE dbo.horarios_laborales ADD sucursal NVARCHAR(50) NULL;
GO
IF COL_LENGTH('dbo.calendario_excepciones', 'sucursal') IS NULL
    ALTER TABLE dbo.calendario_excepciones ADD sucursal NVARCHAR(50) NULL;
GO
IF COL_LENGTH('dbo.usuarios', 'sucursal') IS NULL
    ALTER TABLE dbo.usuarios ADD sucursal NVARCHAR(50) NULL;
GO
IF COL_LENGTH('dbo.usuarios', 'horario_id') IS NULL
    ALTER TABLE dbo.usuarios ADD horario_id INT NULL CONSTRAINT fk_usuarios_horario REFERENCES dbo.horarios_laborales(id);
GO
IF COL_LENGTH('dbo.tickets', 'horario_id') IS NULL
    ALTER TABLE dbo.tickets ADD horario_id INT NULL CONSTRAINT fk_tickets_horario REFERENCES dbo.horarios_laborales(id);
GO

IF NOT EXISTS (SELECT 1 FROM dbo.configuracion WHERE clave = 'horarios.sucursales_aplicado')
BEGIN
    DECLARE @j TABLE (nombre NVARCHAR(100), sucursal NVARCHAR(50), i1 TIME, f1 TIME, i2 TIME, f2 TIME);
    INSERT INTO @j VALUES
        (N'Guayaquil (almuerzo 13:00-14:00)',     N'Guayaquil', '08:00', '13:00', '14:00', '17:00'),
        (N'Quito turno 1 (almuerzo 12:30-13:30)', N'Quito',     '08:30', '12:30', '13:30', '17:30'),
        (N'Quito turno 2 (almuerzo 13:30-14:30)', N'Quito',     '08:30', '13:30', '14:30', '17:30');

    DECLARE @nombre NVARCHAR(100), @suc NVARCHAR(50), @i1 TIME, @f1 TIME, @i2 TIME, @f2 TIME, @h INT;
    DECLARE c CURSOR LOCAL FAST_FORWARD FOR SELECT nombre, sucursal, i1, f1, i2, f2 FROM @j;
    OPEN c;
    FETCH NEXT FROM c INTO @nombre, @suc, @i1, @f1, @i2, @f2;
    WHILE @@FETCH_STATUS = 0
    BEGIN
        IF NOT EXISTS (SELECT 1 FROM dbo.horarios_laborales WHERE nombre = @nombre AND activo = 1)
        BEGIN
            INSERT INTO dbo.horarios_laborales (nombre, zona_horaria, es_predeterminado, activo, sucursal)
            VALUES (@nombre, 'America/Guayaquil', 0, 1, @suc);
            SET @h = SCOPE_IDENTITY();
            INSERT INTO dbo.horario_tramos (horario_id, dia_semana, hora_inicio, hora_fin)
            SELECT @h, d.n, t.i, t.f
            FROM (VALUES (1),(2),(3),(4),(5)) d(n)
            CROSS JOIN (VALUES (@i1, @f1), (@i2, @f2)) t(i, f);
        END
        FETCH NEXT FROM c INTO @nombre, @suc, @i1, @f1, @i2, @f2;
    END
    CLOSE c;
    DEALLOCATE c;

    INSERT INTO dbo.configuracion (clave, valor, descripcion)
    VALUES ('horarios.sucursales_aplicado', CONVERT(NVARCHAR(30), SYSUTCDATETIME(), 126),
            N'Fecha en que se crearon los horarios de Guayaquil y Quito (no editar)');
    PRINT N'Horarios de Guayaquil y Quito (dos turnos) creados';
END
GO

PRINT N'24_horarios_sucursales.sql aplicado';
GO
