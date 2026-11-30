import type { ReactNode } from "react";
import { Link as RouterLink } from "react-router-dom";
import { Alert, Box, Button, Link, Paper, Typography } from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import PiePrivacidad from "../components/PiePrivacidad";
import { marca } from "../theme";
import { PRIVACIDAD } from "../utils/privacidad";

function Seccion({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <Box component="section" sx={{ mt: 3 }}>
      <Typography variant="h6" component="h2" sx={{ color: marca.navy, fontSize: 17, mb: 1 }}>
        {titulo}
      </Typography>
      <Box sx={{ "& p": { mt: 0, mb: 1.25 }, "& ul": { mt: 0, mb: 1.25, pl: 3 }, "& li": { mb: 0.5 }, fontSize: 15, lineHeight: 1.6 }}>{children}</Box>
    </Box>
  );
}

const Externo = ({ href, children }: { href: string; children: ReactNode }) => (
  <Link href={href} target="_blank" rel="noopener noreferrer">
    {children}
  </Link>
);

/** Aviso de privacidad de la Mesa de Servicios (LOPDP). Página pública: complementa la política general de Aducorp. */
export default function Privacidad() {
  return (
    <Box sx={{ minHeight: "100vh", bgcolor: "background.default" }}>
      <Box sx={{ color: "#fff", background: `linear-gradient(150deg, ${marca.navy} 0%, ${marca.azulOscuro} 55%, ${marca.azul} 100%)`, px: 2, pt: 4, pb: 10 }}>
        <Box sx={{ maxWidth: 820, mx: "auto" }}>
          <Typography variant="h4" component="h1" sx={{ fontWeight: 800, color: "#fff", mb: 1 }}>
            Aviso de privacidad
          </Typography>
          <Typography sx={{ color: marca.celeste, fontSize: 17 }}>Mesa de Servicios · Protección de datos personales</Typography>
        </Box>
      </Box>
      <Box sx={{ maxWidth: 820, mx: "auto", px: 2, mt: -7, pb: 6 }}>
        <Paper sx={{ p: { xs: 2.5, sm: 4 } }}>
          <Box component="img" src="/logo-aducorp.png" alt="ADUCORP" sx={{ height: 48, mb: 2, display: "block" }} />
          <Alert severity="info" sx={{ mb: 1 }}>
            Este aviso complementa la{" "}
            <Externo href={PRIVACIDAD.politicaUrl}>Política de Privacidad y Protección de Datos de Aducorp</Externo>, que se aplica en todo lo
            que aquí no se detalla.
          </Alert>

          <Seccion titulo="1. Responsable del tratamiento">
            <p>
              ADUCORP ASESORES ADUANEROS Y LOGÍSTICOS CÍA. LTDA., Av. Francisco de Orellana, Edificio World Trade Center, Torre B, piso 7,
              oficina 717, Guayaquil, Ecuador.
            </p>
            <p>
              Delegado de Protección de Datos: designado por ADUCORP y compartido con su empresa relacionada Schryver del Ecuador S.A.
              Contacto: <Link href={`mailto:${PRIVACIDAD.dpoCorreo}`}>{PRIVACIDAD.dpoCorreo}</Link>, con la referencia «Protección de Datos».
            </p>
          </Seccion>

          <Seccion titulo="2. Qué datos tratamos">
            <ul>
              <li>Identificación y contacto: nombre, correo electrónico, teléfono y empresa.</li>
              <li>El contenido de su solicitud, los comentarios y los archivos que adjunte.</li>
              <li>Los correos que envíe a la Mesa de Servicios.</li>
              <li>Sus respuestas a la encuesta de satisfacción.</li>
              <li>Datos técnicos: dirección IP, navegador, fecha y hora de acceso y registros de seguridad.</li>
              <li>Para el personal de Aducorp, además: usuario, rol, área y registros de actividad en la plataforma.</li>
            </ul>
            <p>Le pedimos no incluir datos sensibles (por ejemplo, de salud) que no sean necesarios para atender su solicitud.</p>
          </Seccion>

          <Seccion titulo="3. Para qué los usamos">
            <ul>
              <li>Registrar, atender y dar seguimiento a su solicitud, y comunicarnos con usted sobre ella.</li>
              <li>Medir la calidad del servicio mediante encuestas.</li>
              <li>Proteger la plataforma contra accesos indebidos y envíos abusivos.</li>
              <li>Llevar registros de auditoría y cumplir obligaciones legales.</li>
              <li>Elaborar estadísticas internas que no identifican a las personas.</li>
            </ul>
            <p>No usamos estos datos con fines publicitarios ni los vendemos.</p>
          </Seccion>

          <Seccion titulo="4. Base legal">
            <p>
              La ejecución de la relación comercial o de las medidas que usted solicita, su consentimiento al enviar el formulario, nuestro
              interés legítimo en la seguridad de la plataforma y el cumplimiento de obligaciones legales, conforme a la Ley Orgánica de
              Protección de Datos Personales (LOPDP).
            </p>
          </Seccion>

          <Seccion titulo="5. Decisiones automatizadas">
            <p>
              La plataforma sugiere de forma automática la categoría y la prioridad de su solicitud. Esa sugerencia la revisa siempre una
              persona de Aducorp: no tomamos decisiones basadas únicamente en tratamientos automatizados.
            </p>
          </Seccion>

          <Seccion titulo="6. Quién accede y transferencia internacional">
            <p>Solo el personal de Aducorp que atiende su solicitud. Usamos proveedores tecnológicos que actúan como encargados del tratamiento (art. 34 LOPDP):</p>
            <ul>
              <li>
                <b>Amazon Web Services, Inc.</b>: alojamiento de la plataforma y sus respaldos, en servidores ubicados en Ohio, Estados Unidos de
                América.
              </li>
              <li>
                <b>Microsoft Corporation (Microsoft 365)</b>: correo electrónico, con servidores en Estados Unidos u otros países donde opera el
                servicio.
              </li>
            </ul>
            <p>
              Estos proveedores solo tratan los datos siguiendo instrucciones de ADUCORP, no los usan para fines propios y están obligados a
              mantener su confidencialidad y seguridad. Esto implica una transferencia internacional de datos, que ADUCORP ampara en garantías
              adecuadas conforme a la LOPDP: acuerdos de tratamiento de datos con cláusulas contractuales tipo, cifrado de la información y
              controles de acceso. Puede pedir más información sobre estas garantías al Delegado de Protección de Datos.
            </p>
            <p>No compartimos sus datos con otros terceros, salvo requerimiento de autoridad competente.</p>
          </Seccion>

          <Seccion titulo="7. Cuánto tiempo los conservamos">
            <p>
              Las solicitudes, sus comentarios y adjuntos se conservan hasta cinco (5) años después de cerradas; luego se eliminan o
              anonimizan. Los registros técnicos de seguridad se conservan solo el tiempo necesario para ese fin.
            </p>
          </Seccion>

          <Seccion titulo="8. Seguridad">
            <p>
              Aplicamos cifrado en las comunicaciones, control de accesos con verificación en dos pasos para el personal, respaldos y
              registros de auditoría.
            </p>
          </Seccion>

          <Seccion titulo="9. Cookies">
            <p>
              La Mesa usa únicamente cookies y almacenamiento técnico necesarios para mantener su sesión y sus preferencias. No usamos cookies
              de análisis ni de publicidad.
            </p>
          </Seccion>

          <Seccion titulo="10. Sus derechos">
            <p>
              Puede solicitar acceso, rectificación y actualización, eliminación, oposición, portabilidad, suspensión del tratamiento y a no
              ser objeto de decisiones basadas únicamente en valoraciones automatizadas, así como revocar su consentimiento.
            </p>
            <p>
              Escriba al Delegado de Protección de Datos a <Link href={`mailto:${PRIVACIDAD.dpoCorreo}`}>{PRIVACIDAD.dpoCorreo}</Link> con la
              referencia «Protección de Datos», o por escrito a nuestra dirección, usando el{" "}
              <Externo href={PRIVACIDAD.formatoDerechosUrl}>formato de solicitud de derechos</Externo>. Responderemos dentro de los plazos de
              la ley. Si no está conforme con la respuesta, puede acudir a la Superintendencia de Protección de Datos Personales.
            </p>
          </Seccion>

          <Seccion titulo="11. Cambios a este aviso">
            <p>Podemos actualizar este aviso. La versión vigente y su fecha estarán siempre publicadas en esta página.</p>
          </Seccion>

          <Typography variant="body2" color="text.secondary" sx={{ mt: 3 }}>
            Versión {PRIVACIDAD.version} · vigente desde el {PRIVACIDAD.vigencia}.
          </Typography>
          <Button component={RouterLink} to="/solicitud" startIcon={<ArrowBackIcon />} sx={{ mt: 2 }}>
            Ir al formulario de solicitudes
          </Button>
        </Paper>
        <PiePrivacidad />
      </Box>
    </Box>
  );
}
