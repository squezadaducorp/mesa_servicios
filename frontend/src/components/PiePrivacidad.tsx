import { Link as RouterLink } from "react-router-dom";
import { Link, Typography } from "@mui/material";
import { PRIVACIDAD } from "../utils/privacidad";

/** Pie de las páginas públicas y del inicio de sesión: enlaces al aviso de la Mesa y a la política de Aducorp (LOPDP). */
export default function PiePrivacidad({ claro = false }: { claro?: boolean }) {
  const color = claro ? "rgba(255,255,255,0.8)" : "text.secondary";
  return (
    <Typography variant="caption" component="footer" sx={{ display: "block", textAlign: "center", mt: 3, color }}>
      © {new Date().getFullYear()} ADUCORP ·{" "}
      <Link component={RouterLink} to="/privacidad" color="inherit" underline="always">
        Aviso de privacidad
      </Link>{" "}
      ·{" "}
      <Link href={PRIVACIDAD.politicaUrl} target="_blank" rel="noopener noreferrer" color="inherit" underline="always">
        Política de privacidad de Aducorp
      </Link>
    </Typography>
  );
}
